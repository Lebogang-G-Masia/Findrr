from findrr.search.location import location_matches_targets, mentions_south_africa
from findrr.search.title_match import significant_tokens, title_matches


def test_title_matches_requires_all_significant_words():
    assert title_matches("Data Analyst", "Senior Data Analyst (Fintech)")
    assert title_matches("Data Analyst", "Data Analysts")
    assert title_matches("Head of Sales", "Head of Sales - EMEA")
    assert not title_matches("Data Analyst", "Data Engineer")
    assert not title_matches("", "Anything")
    assert significant_tokens("C# and C++ Developer") == {"c#", "c++", "developer"}


def test_south_africa_evidence_is_whole_word():
    assert mentions_south_africa(["Sandton, Gauteng"])
    assert mentions_south_africa([None, "Remote - South Africa"])
    assert not mentions_south_africa(["Capetown Avenue, Boston"])
    assert not mentions_south_africa(["Durbanville Road, Perth"])


def test_location_targets():
    assert location_matches_targets("Cape Town, South Africa", ["cape town"])
    assert not location_matches_targets("Cape Town", ["Town Hall"])
