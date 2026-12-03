from datetime import date, datetime, timedelta, timezone

from app.services.edgar_triggers import AUDITOR_RE, TRIGGER_BY_KEY, Candidate, Hit, _excluded, score_candidate
from app.services.filters import freshness_hours_for, is_potential_pay_verification, is_senior_finance_title, parse_compensation, title_is_in_scope

NOW = datetime.now(timezone.utc)


def test_plain_cfo_and_vp_finance_titles_are_in_scope():
    assert title_is_in_scope("CFO", [])
    assert title_is_in_scope("VP, Finance & Accounting", [])
    assert title_is_in_scope("Chief Accounting Officer", [])
    assert not title_is_in_scope("Senior Software Engineer", [])


def test_senior_titles_get_14_day_window():
    assert is_senior_finance_title("Chief Financial Officer")
    assert not is_senior_finance_title("Assistant Controller")
    assert freshness_hours_for("CFO") == 14 * 24
    assert freshness_hours_for("Senior Financial Analyst, FP&A") == 72


def test_ten_day_old_cfo_role_without_pay_goes_to_pay_to_verify():
    comp = parse_compensation("Competitive")
    ok, reason, _, fresh = is_potential_pay_verification(
        title="Chief Financial Officer", location="Remote - United States", country_code="US", workplace_type="remote",
        compensation=comp, source_updated_at=NOW - timedelta(days=10), observed_at=NOW, targets=[], hybrid_zip="30642")
    assert ok and fresh and "pay to verify" in reason.lower()


def test_onsite_atlanta_cfo_is_reviewable_but_onsite_elsewhere_is_not():
    comp = parse_compensation("")
    ok, reason, loc_verified, _ = is_potential_pay_verification(
        title="CFO", location="Atlanta, GA", country_code="US", workplace_type="onsite",
        compensation=comp, source_updated_at=NOW, observed_at=NOW, targets=[], hybrid_zip="30642")
    assert ok and not loc_verified and "Georgia" in reason
    ok, _, _, _ = is_potential_pay_verification(
        title="CFO", location="Denver, CO", country_code="US", workplace_type="onsite",
        compensation=comp, source_updated_at=NOW, observed_at=NOW, targets=[], hybrid_zip="30642")
    assert not ok


def test_undated_senior_role_is_flagged_not_dropped():
    ok, reason, _, fresh = is_potential_pay_verification(
        title="Fractional CFO", location="Remote - US", country_code="US", workplace_type="remote",
        compensation=parse_compensation(""), source_updated_at=None, observed_at=NOW, targets=[], hybrid_zip="30642")
    assert ok and not fresh and "still open" in reason


def _hit(key: str, days_ago: int) -> Hit:
    return Hit(TRIGGER_BY_KEY[key], "0000000001", "Acme Corp", "0000000001-26-000001", "8-K", date.today() - timedelta(days=days_ago), "", "a.htm", [], [])


def test_stacked_triggers_outscore_single_trigger():
    single = Candidate("1", "Acme", hits=[_hit("auditor_change", 5)], info={"exchanges": ["OTC"], "category": "", "links": {}})
    stacked = Candidate("1", "Acme", hits=[_hit("non_reliance", 5), _hit("cfo_departure", 5)], context=[_hit("going_concern", 40)],
                        info={"exchanges": ["OTC"], "category": "", "links": {"proxy": "x"}})
    s1, s2 = score_candidate(single, date.today()), score_candidate(stacked, date.today())
    assert s2["trigger"] == 25 and s2["trigger"] > s1["trigger"]
    assert s2["service_fit"] == 40 and s2["service_fit"] <= 40 and s2["practical"] <= 15 and s2["reachability"] <= 20


def test_large_accelerated_and_own_company_excluded():
    hits = [_hit("cfo_departure", 1)]
    assert _excluded({"category": "Large accelerated filer", "entity_type": "operating", "sic": "3571"}, hits, set(), "0000000002")
    assert _excluded({"category": "", "entity_type": "operating", "sic": "7372"}, hits, {"1082733"}, "0001082733")
    assert _excluded({"category": "Non-accelerated filer", "entity_type": "operating", "sic": "7372"}, hits, set(), "0000000003") is None
    assert _excluded({"category": "", "entity_type": "operating", "sic": "6770"}, hits, set(), "0000000004")


def test_auditor_regex_finds_firm_names():
    text = "On October 10, 2026, the Board dismissed Smith & Jones CPAs, P.C. and engaged Fruci & Associates II, PLLC as its independent registered public accounting firm."
    found = [m.group(1) for m in AUDITOR_RE.finditer(text)]
    assert any("Fruci & Associates II, PLLC" in f for f in found)


def test_no_amendment_forms_in_edgar_queries():
    # EDGAR full-text search returns zero hits when "/A" forms are in the list; base forms already include amendments.
    from app.services.edgar_triggers import TRIGGERS
    assert all("/A" not in t.forms for t in TRIGGERS)
