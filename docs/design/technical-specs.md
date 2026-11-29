# Technical Design Specifications (Findrr)

- **Document Version:** 1.0.0
- **Status:** Presented for Review (Bootstrap Gate 5)
- **Author:** Senior Software Engineer / Technical Architect / ML Engineer (Findrr AI Pair)
- **Project Owner:** Lebogang Masia
- **Last Updated:** 2026-11-02

---

## 1. Domain Models & Pydantic Schemas

All core domain entities are defined using Pydantic v2 schemas to ensure runtime type safety, serialization parity, and schema validation.

### 1.1 Profile Domain Schemas
```python
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, EmailStr, Field


class ProvenanceSource(str, Enum):
    MANUAL = "MANUAL"
    RESUME_UPLOAD = "RESUME_UPLOAD"
    LINKEDIN = "LINKEDIN"
    GITHUB = "GITHUB"


class ProfileCategory(str, Enum):
    EDUCATION = "EDUCATION"
    EXPERIENCE = "EXPERIENCE"
    SKILL = "SKILL"
    CERTIFICATION = "CERTIFICATION"
    PROJECT = "PROJECT"


class ProfileEntryCreate(BaseModel):
    category: ProfileCategory
    title: str
    organization: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    description: Optional[str] = None
    source: ProvenanceSource = ProvenanceSource.MANUAL
    is_verified: bool = False


class UserProfileDTO(BaseModel):
    id: str
    full_name: str
    email: EmailStr
    phone: Optional[str] = None
    location: Optional[str] = None
    professional_summary: Optional[str] = None
    entries: List[ProfileEntryCreate] = Field(default_factory=list)
```

### 1.2 Search & Discovery Schemas
```python
class SearchBounds(BaseModel):
    min_results: int = Field(default=2, ge=2, le=10)
    max_results: int = Field(default=10, ge=2, le=10)


class SearchTermDTO(BaseModel):
    id: str
    term: str
    similarity_score: float
    is_accepted: bool


class JobPostingDTO(BaseModel):
    id: str
    title: str
    company: str
    location: Optional[str]
    description: str
    required_skills: List[str]
    source_url: str
    direct_apply_url: str
    content_hash: str
    status: str                          # ACTIVE | CLOSED | EXPIRED | UNCERTAIN | UNAVAILABLE
    availability_evidence: Optional[str]  # why `status` was assigned
    availability_checked_at: Optional[datetime]
    posting_date: Optional[str]           # only when the page states it
```

**Discovery contract notes (2026-11-26):**
- `findrr search run` takes its result bounds from the profile's saved search configuration. `--min` and `--max` override it only when given. `--title` replaces only the searched title; locations, remote preference and seniority still come from the profile.
- An unsolved CAPTCHA stops discovery. `DiscoveryMetrics.halted_reason` is set, the challenge page is never parsed for links, and the CLI exits with code 2.
- `findrr search run` searches the primary title, then each accepted non-MOCK term (`PostingService.discover_all_for_profile`). Each term is bounded 2–10 independently, its postings are linked through `search_term_id`, and the term is marked `SEARCHED`. A halt stops the remaining queries. `--primary-only` opts out.
- Debug snapshots (`last_search_page.html/.png`) are written to the directory of `--log-file`.
- The parser never substitutes the search query for a missing posting title. It never sets `posting_date` unless the page states one.
- Availability classification follows `docs/design/database-design.md` §3.6.

---

## 2. Service Interfaces & Contracts

### 2.1 Module 1: `ProfileService`
```python
from abc import ABC, abstractmethod


class IProfileService(ABC):
    @abstractmethod
    def create_profile(self, profile_data: UserProfileDTO) -> UserProfileDTO:
        """Create and store a new user profile."""
        pass

    @abstractmethod
    def ingest_resume(self, file_path: str) -> List[ProfileEntryCreate]:
        """Extract unverified profile entries from a resume document."""
        pass

    @abstractmethod
    def synthesize_generalized_title(self, profile_id: str) -> dict:
        """Analyze verified profile facts and synthesize a generalized job title."""
        pass
```

### 2.1a Active profile (US-017)
`findrr.services.active_profile.resolve_profile_id(profile_repo, explicit=None)` is the single rule for which profile a command acts on:
1. an explicit ID, which must exist;
2. otherwise the stored active profile, if it still exists;
3. otherwise the only profile;
4. otherwise `ProfileSelectionError`, with guidance to run `findrr profile use <id>`.

`remember_active_after_create` keeps the current profile active when another is created.

### 2.2 Module 3: `SearchTermService`
```python
class ISearchTermService(ABC):
    @abstractmethod
    def expand_titles(self, generalized_title: str, skills: List[str]) -> List[str]:
        """Invoke Model 1 to generate alternative candidate titles."""
        pass

    @abstractmethod
    def validate_and_filter(
        self, primary_title: str, candidate_titles: List[str], threshold: float = 0.70
    ) -> List[SearchTermDTO]:
        """Invoke Model 2 to score semantic similarity and reject duplicates."""
        pass
```

**Implementation (2026-11-26):** `findrr.services.search_term_service.SearchTermService.generate_for_profile(profile_id, allow_mock=False)` runs **one** generation pass (no retry loop) in this order:
1. Model 1 expands the active title, using verified skills and the saved seniority.
2. Exact duplicates are rejected, using normalised strings against the primary title and earlier accepted terms.
3. Model 2 scores relevance and near-duplicates (FR-010 and FR-011 thresholds from `findrr.config`).
4. The optional cap `FINDRR_MAX_ACCEPTED_TERMS` applies. It has no default, because no value is approved.
5. Every outcome is persisted.

If either model would run as MOCK, it raises `MockInferenceNotAllowedError` unless `allow_mock` is set. MOCK terms are stored with `is_mock=1` and are never searched. CLI: `findrr terms generate [--allow-mock]` and `findrr terms list`.

### 2.3 Module 4: Job discovery (US-025, ADR 0005, D-013)

Discovery reads employers' own ATS job boards through their official public endpoints. It uses no browser and no search engine.

```python
class IJobDiscoveryEngine(ABC):          # findrr.search.engine (NFR-010)
    def discover(self, title, target_locations=None, remote_preference=None,
                 seniority_level=None, search_term_id=None,
                 min_results=2, max_results=10) -> Tuple[List[JobPostingCreate], DiscoveryMetrics]: ...

class AtsDiscoveryEngine(IJobDiscoveryEngine):
    def __init__(self, board_repo: BoardRepository, adapters: Dict[str, AtsAdapter]): ...
```

| Component | Module | Contract |
|---|---|---|
| `PoliteHttpClient` | `findrr.search.http_client` | HTTPS only. Checks robots.txt (RFC 9309, `findrr.search.robots`) before every request and after a redirect. A 4xx robots.txt allows all; a 5xx or unreachable one blocks the host. Plain user agent. Minimum interval per host. Response size limit. After a 429 from a host, sends nothing more to that host in the run (`RateLimited`). One documented robots exception: `data.commoncrawl.org/cc-index/`, whose robots.txt says downloading data is welcome. |
| `GreenhouseAdapter` | `findrr.search.ats.greenhouse` | `GET boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true`. Candidates come from the US and EU board hosts (`boards`, `job-boards`, `eu.boards`, `eu.job-boards`), and the same API serves both. |
| `WorkableAdapter` | `findrr.search.ats.workable` | `GET apply.workable.com/api/v1/widget/accounts/{board}?details=true` (the target of the documented `www.workable.com/api/accounts/{board}`). Workable's robots.txt signals `ai-train=no`. |
| `CommonCrawlIndex` | `findrr.search.commoncrawl` | Latest crawl from `index.commoncrawl.org/collinfo.json` (allowed by robots.txt). Board names from `cluster.idx` and the CDX shards on `data.commoncrawl.org`, read by binary search over byte ranges. The URL-index query API is disallowed by robots.txt and never called. |
| `BoardRegistryService` | `findrr.services.board_registry_service` | `refresh()` adds CANDIDATE boards. `verify()` checks due boards (one worker per ATS host; SQLite writes on the main thread) and stores the outcome. Rate-limited checks are not stored and stay due. |

- **Registry status** (`BoardStatus`): `CANDIDATE` (not yet checked), `ACTIVE` (South African postings at the last check), `NO_LOCAL_POSTINGS`, `NOT_FOUND` (HTTP 404; never re-checked) and `ERROR` (re-checked next time).
- **Matching** (`findrr.search.title_match`): a posting matches when every significant word of the searched title appears in the posting title, after lower-casing and plural folding. Synonyms come from Module 3's accepted terms. There is no numeric threshold.
- **Location** (`findrr.search.location`): only South African postings are considered. Workable uses `countryCode == "ZA"`; Greenhouse matches South African place names in its location and office text. When target locations are set, a posting must name one of them, unless it is remote and the remote preference is REMOTE, HYBRID or ANY.
- **Availability evidence:** a posting published on the employer's own board is `ACTIVE`, with the evidence "Published as open on the employer's {ATS} job board ({board}), read through its official API at {time}". If Greenhouse's `application_deadline` has passed, the posting is `EXPIRED`.
- **Limits:** the 2–10 bounds of FR-013 apply. Fewer results are returned as found (FR-017). Each board is fetched at most once per run, and each fetch refreshes the registry evidence.
- **Untrusted content:** posting HTML becomes plain text (script and style removed), with descriptions capped at 20,000 characters and fields at 500. It is never followed as instructions.
- **CLI:** `findrr boards refresh [--ats A] [--crawl ID]`, `findrr boards verify [--ats A] [--limit N]`, `findrr boards list`, and `findrr search run` (no `--headless`: there is no browser).

### 2.4 Module 5: `ApplicationPrepService`
```python
class IApplicationPrepService(ABC):
    @abstractmethod
    def analyze_requirements(self, posting_id: str) -> List[str]:
        """Extract required skills and prerequisites from posting description."""
        pass

    @abstractmethod
    def generate_tailored_cv(
        self, profile_id: str, posting_id: str, output_format: str = "PDF"
    ) -> str:
        """Generate tailored CV strictly grounded in verified facts, returning file path."""
        pass
```

### 2.5 Module 9: `InferenceService`
```python
class IInferenceService(ABC):
    @abstractmethod
    def generate_text(self, model_id: str, prompt: str, **kwargs) -> str:
        """Execute text generation forward pass on CPU."""
        pass

    @abstractmethod
    def compute_similarity(self, text_a: str, text_b: str) -> float:
        """Execute bi-encoder embedding and return cosine similarity."""
        pass

    @abstractmethod
    def verify_model_integrity(self, model_id: str, version: str) -> bool:
        """Verify SHA-256 checksums of all model bundle artifacts against manifest."""
        pass
```

---

**Runner contracts (2026-11-26):**
- **ML-001:** the prompt is `expand titles: <title> | skills: <up to 5, or general> | level: <ANY|ENTRY|MID|SENIOR|LEAD>`. This uses the app's `SeniorityLevel` values; the level is `ANY` when none is set. Decoding: `num_beams=2`, `do_sample=False`, `repetition_penalty=1.0` (D-010), read from the bundle's `preprocess_config.json` with these defaults. **Decoding is constrained (D-007)** by `findrr.ml.title_constraint.TitleTrieConstraint` over the bundle's `titles.json`. Only complete, distinct dictionary titles are returned (up to `max_titles`, `max_new_tokens` 64, both read from `preprocess_config.json`). No complete title raises `InferenceExecutionError`.
- **ML-003 (ONNX):** reads `<dir>/manifest.json` and verifies integrity before loading. Generation is greedy and autoregressive over the full-sequence graph (`input_ids` → `logits`). It stops at EOS or `<|im_end|>`; the step budget is `config.json` `max_generation_length` (default 256). The system prompt is identical to the training notebook's. The output must be JSON `{summary_statement: str, matched_skills: list}`, and every matched skill must appear in the verified facts. Otherwise `InferenceExecutionError` is raised; MOCK output is never substituted.

### 2.6 Configuration (`findrr.config`)
The CLI loads `.env` at startup (`python-dotenv`); real environment variables take precedence. These thresholds are **provisional** (BR-006) until they are evaluated and approved:

| Variable | Default | Requirement |
|---|---|---|
| `FINDRR_RELEVANCE_THRESHOLD` | 0.70 | FR-010 |
| `FINDRR_DEDUP_THRESHOLD` | 0.88 | FR-011 |
| `FINDRR_HTTP_MIN_INTERVAL` | 1.0 s | US-025: minimum gap between requests to one host |
| `FINDRR_HTTP_TIMEOUT` | 30 s | US-025: per-request timeout |
| `FINDRR_BOARD_RECHECK_DAYS` | 7 | US-025: re-check a registered board after this many days |
| `FINDRR_HTTP_USER_AGENT` | `Findrr/0.1 (job-search client; respects robots.txt)` | US-025: plain client identity, never a browser disguise |

An invalid value (not a number, or outside 0–1) logs an error and falls back to the default.

### 2.7 Document generation (Module 5)
CV and cover-letter templates state only facts from verified profile entries or from the posting. They add no adjectives, proficiency levels, achievements or fallback skill claims. A section with no verified facts is omitted. Dates appear only as the user entered them. Output is Markdown; DOCX and PDF are not implemented (D-003).

## 3. Error Handling & Exception Hierarchy

```python
class FindrrError(Exception):
    """Base exception for all Findrr application errors."""

    pass


class ModelIntegrityError(FindrrError):
    """Raised when an artifact checksum mismatch is detected."""

    pass


class ModelArtifactMissingError(FindrrError):
    """Raised when required model files are absent from disk."""

    pass


class FactGroundingViolationError(FindrrError):
    """Raised when generated text contains claims absent from verified profile facts."""

    pass


class ScrapingBlockedError(FindrrError):
    """Raised when a web destination blocks automation or presents CAPTCHA."""

    pass
```
