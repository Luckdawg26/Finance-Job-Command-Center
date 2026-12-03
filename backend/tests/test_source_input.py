from app.services.source_input import normalize_source_input


def test_greenhouse_board_url_normalizes_and_overrides_wrong_type():
    parsed = normalize_source_input("lever", "https://boards.greenhouse.io/airtable/jobs/12345")
    assert parsed.source_type == "greenhouse"
    assert parsed.identifier == "airtable"
    assert parsed.detected_from_url is True


def test_lever_and_ashby_board_urls_normalize():
    lever = normalize_source_input("greenhouse", "https://jobs.lever.co/crowdhealth")
    ashby = normalize_source_input("lever", "https://jobs.ashbyhq.com/benchling/abc123")
    assert (lever.source_type, lever.identifier, lever.detected_from_url) == ("lever", "crowdhealth", True)
    assert (ashby.source_type, ashby.identifier, ashby.detected_from_url) == ("ashby", "benchling", True)


def test_smartrecruiters_public_board_url_normalizes():
    smartrecruiters = normalize_source_input("greenhouse", "https://jobs.smartrecruiters.com/example-company/openings")
    assert (smartrecruiters.source_type, smartrecruiters.identifier, smartrecruiters.detected_from_url) == ("smartrecruiters", "example-company", True)


def test_short_identifier_and_unsupported_url_remain_explicit():
    short = normalize_source_input("greenhouse", " armada ")
    unsupported = normalize_source_input("lever", "https://www.linkedin.com/jobs/view/123")
    assert (short.source_type, short.identifier, short.detected_from_url) == ("greenhouse", "armada", False)
    assert unsupported.source_type == "lever"
    assert unsupported.identifier == "https://www.linkedin.com/jobs/view/123"
    assert unsupported.detected_from_url is False
