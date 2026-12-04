# Findrr: Project Status

> Read at the start of every session. Update at the end of every session.
> Record only facts. Mark anything not actually performed and verified as **unverified** or **not started**.
> Keep this file short. Move old session-log entries into `docs/archive/` when the log exceeds 5 entries.

## Snapshot

| Field | Value |
|---|---|
| Last updated | 2026-12-04 |
| Current milestone | Milestone 2 (Additional Functionality) |
| Current phase | Milestone 2, Iteration 8 (parallel: US-012, US-014, ML-003 notebook, ML-001 skills fix) |
| Current iteration | Milestone 2, Iteration 8 |
| Current branch | several (one per stream) |
| Open PR | none yet |
| Latest release | None |

## Current task

Iteration 8 runs four independent streams on separate branches: US-012 DOCX/PDF export, US-014 extractive company research, the ML-003 dataset spec and notebook 03 rewrite (D-006), and the ML-001 skills off-topic defect.

## Awaiting merge or approval

- Owner action after PR #55: build the board registry on your machine (`findrr boards refresh`, then `findrr boards verify`; Greenhouse takes about 75 minutes at 1 request a second, and Workable needs several runs because it rate-limits).

## Next step

1. Merge the Iteration 8 PRs as they pass CI (self-merge under the owner's 2026-12-04 delegation).
2. Milestone 3 (UI): Penpot designs for desktop and mobile. The Penpot MCP is not connected in this session.

## Blockers

- Workable answered HTTP 429 at 1 request a second (2026-11-29); Findrr now stops requests to it for the run. Its registry builds slowly across runs.

## Bootstrap and approval tracker

| Gate | Status | Approved by user |
|---|---|---|
| 1. Environment and repository | Approved | Yes |
| 2. Initial Project Plan and Roadmap | Approved | Yes |
| 3. SRS and Product Backlog | Approved | Yes |
| 4. Machine Learning Development Plan | Approved | Yes |
| 5. Initial Architecture and Design | Approved | Yes |
| Final approval to begin implementation | Approved | Yes |

Statuses: Not started / In progress / Presented for review / Approved / Changes requested.

## Environment verification

Mark an item verified only after the check has actually been run.

| Item | Status |
|---|---|
| GitHub repository | Verified (`Lebogang-G-Masia/Findrr`; made **public** by the user on 2026-11-26) |
| `main` branch protection configured | Verified 2026-11-26 via API read-back: PR required (0 approvals), 4 required checks, admins enforced, force push and deletion blocked |
| GitHub access (gh or MCP) works | Verified (`gh` authenticated as `Lebogang-G-Masia`) |
| Penpot MCP access works | Verified (Connected to active design file `UI Design`, read operations validated) |
| Python environment initialised | Verified (Python 3.14.8 on Arch Linux; `pyproject.toml`, `.env.example`) |
| Laptop hardware, OS and GPU documented | Verified (Intel i5-1235U, 7.4GiB RAM, Arch Linux, no dedicated GPU) |
| CI (lint, tests, file-size check, secret scan) running | Verified (GitHub Actions PR run `41440805215` and push run `41440800224` all 4 checks passed) |

## Model status

| Model | Spec approved | Notebook written | Trained by user | Artifacts supplied | Integration verified (real inference) |
|---|---|---|---|---|---|
| `title-expander` (ML-001) | Approved (Gate 4; amended by D-004, D-007, D-009, D-010) | Yes (v2.1.0 ONNX export, PR #40) | Yes (run 5, 2026-11-27; v2.0.0) | Yes (`models/title-expander/v2.1.0/`, SHA-256 verified; v2.0.0 superseded) | **Yes**, 2026-11-27 (v2.1.0 ONNX): all Kaggle metrics identical to v2.0.0; laptop precision 0.828, 456 ms mean, peak 486 MB, no PyTorch |
| `similarity-evaluator` (ML-002) | Approved (Gate 4; amended by D-008) | Yes (`notebooks/02_train_similarity_evaluator.ipynb`) | Yes (2026-11-26) | Yes (`models/similarity-evaluator/v1.1.0/`, SHA-256 verified) | **Yes**, 2026-11-27: Kaggle values reproduced exactly; 119 MB after PR #37 |
| `application-tailor` (ML-003) | Approved (Gate 4) | Yes (`notebooks/03_train_application_tailor.ipynb`) | No | No | No |

## Documents

| Document | Status |
|---|---|
| Project Plan | Approved (`docs/project-plan.md`) |
| SRS | Approved (`docs/requirements/srs.md`) |
| Product Backlog | Approved (`docs/requirements/product-backlog.md`) |
| Software Architecture Document | Authored and presented (`docs/design/software-architecture.md`) |
| Technical Design Specifications | Authored and presented (`docs/design/technical-specs.md`) |
| Database Design Document | Authored and presented (`docs/design/database-design.md`) |
| API Specification | Authored and presented (`docs/design/api-spec.md`) |
| Machine Learning Architecture Document | Approved (`docs/ml/ml-architecture.md`) |
| Model Specifications | Approved (`docs/ml/models/`) |
| Model Registry | Initialized (`docs/ml/model-registry.md`) |
| UI/UX designs | Skeleton created (`docs/design/ui-ux.md`; Penpot MCP verified, design starts in M3) |
| Test Plan | Authored and presented (`docs/testing/test-plan.md`) |
| Architecture Decision Records | Authored ADRs 0001–0005 (`docs/adr/`; ADR 0005 accepted 2026-11-28, supersedes ADR 0004 in part) |

## Open decisions

See `docs/DECISIONS_PENDING.md`. Count of open items: 0

## Session log (newest first)

| Date | Summary | Branch / PR |
|---|---|---|
| 2026-12-04 | Iteration 7 closed: PR #55 (US-025) merged by the owner on 2026-11-29 (verified with `gh pr view`). Owner instruction 2026-12-04: "Finish building project. Make all decisions by yourself. Deploy sub agents"; decisions are now made by Claude under that delegation and recorded in `DECISIONS_PENDING.md`. Iteration 8 runs four streams in parallel: US-012, US-014, ML-003 notebook rewrite, ML-001 skills defect. Older log rows moved to `docs/archive/session-history.md`. | docs/close-iteration-7 |
| 2026-11-29 | US-025 implemented (Iteration 7). New: polite HTTP client (RFC 9309 robots matcher, plain user agent, per-host interval, size limit, 429 circuit breaker); Greenhouse (US and EU hosts) and Workable adapters; Common Crawl index-file reader (range requests on `data.commoncrawl.org`); `ats_boards` registry with evidence; `AtsDiscoveryEngine`; `findrr boards refresh/verify/list`. Removed the Google engine and query builder; driver lost `--disable-blink-features=AutomationControlled`, the fake user agent and `--no-sandbox`. Found and recorded: the D-013 spike had used the robots-disallowed Common Crawl index API. Live check (test DB, git-ignored): refresh found 4,253 Greenhouse and 3,860 Workable candidates; 400 Greenhouse boards checked gave 4 ACTIVE boards; `search run` returned real Johannesburg postings with evidence, and 0 for "Data Scientist" with nothing fabricated. All tests pass (1 skip: onnx not installed). | feature/us-025-ats-discovery |
| 2026-11-29 | D-013 resolved by the owner: option B. Autonomous board registry over Greenhouse and Workable (candidates from Common Crawl, live check before admission, stored evidence, scheduled re-checks); Recruitee dropped; Careerjet to be raised again for Milestone 4 (new US-026). ADR 0005, FR-012, US-025 and architecture §4.1 updated. Docs only. | docs/d013-decision-b |
| 2026-11-29 | PR #52 (D-002 F2) merged by the user. D-013 spike (owner wants autonomous discovery): read Greenhouse, Lever, Workable, Recruitee, SmartRecruiters, Common Crawl and Wikidata terms; measured coverage from the laptop. Greenhouse: 4,184 boards from Common Crawl, 3,455 live, 50 with South African postings, 258 postings. Workable sample: 3. Wikidata route: 3 of 435 company sites link to these systems. Recruitee needs a token from 2027-02-10. Options and recommendation (B) recorded. Spike data kept out of git. | docs/d013-autonomous-board-registry |
| 2026-11-28 | D-002 resolved by the owner: F2, ATS adapters only (Greenhouse, Lever, Workable, Recruitee), chosen as the most reliable free option. Wrote ADR 0005 (supersedes ADR 0004 for the discovery source); amended FR-012, NFR-010 and AC-004; US-008 marked superseded; added US-025; updated traceability and architecture §4.1. Raised D-013 (source of the employer list). Docs only; no code changed. | docs/d002-decision-f2 |
