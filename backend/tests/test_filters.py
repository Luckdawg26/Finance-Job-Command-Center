from datetime import datetime, timezone

from app.services.filters import hard_qualification, is_fresh, is_potential_pay_verification, is_us_role, parse_compensation


def test_accepts_verified_hourly_compensation_at_threshold():
    comp = parse_compensation("$100 - $125 per hour")
    assert comp.verified is True
    assert comp.hourly_equivalent == 100


def test_rejects_missing_compensation_without_guessing():
    comp = parse_compensation("Competitive pay based on experience")
    assert comp.verified is False
    qualified, reason, _, _ = hard_qualification(
        title="Fractional CFO", location="Remote - United States", country_code="US", workplace_type="remote",
        compensation=comp, source_updated_at=datetime.now(timezone.utc), observed_at=datetime.now(timezone.utc),
        targets=["Fractional CFO"], min_hourly_rate=100, min_annual_base=208000, hybrid_zip="30642",
    )
    assert qualified is False
    assert "Compensation" in reason or "compensation" in reason


def test_surfaces_otherwise_eligible_missing_pay_as_potential_not_qualified():
    comp = parse_compensation("Competitive pay based on experience")
    potential, reason, location_verified, fresh = is_potential_pay_verification(
        title="Fractional CFO", location="Remote - United States", country_code="US", workplace_type="remote",
        compensation=comp, source_updated_at=datetime.now(timezone.utc), observed_at=datetime.now(timezone.utc),
        targets=["Fractional CFO"], hybrid_zip="30642",
    )
    assert potential is True
    assert location_verified and fresh
    assert "pay to verify" in reason.lower()


def test_accepts_verified_annual_compensation_at_threshold():
    comp = parse_compensation("Base salary range: $208,000 - $240,000 annually")
    assert comp.verified is True
    assert comp.annual_min == 208000


def test_rejects_below_threshold_even_when_salary_is_explicit():
    comp = parse_compensation("$175,000 - $205,000 annual base salary")
    qualified, reason, _, _ = hard_qualification(
        title="Interim CFO", location="Remote - US", country_code="US", workplace_type="remote",
        compensation=comp, source_updated_at=datetime.now(timezone.utc), observed_at=datetime.now(timezone.utc),
        targets=["Interim CFO"], min_hourly_rate=100, min_annual_base=208000, hybrid_zip="30642",
    )
    assert qualified is False
    assert "below" in reason


def test_accepts_reviewable_atlanta_hybrid_role():
    comp = parse_compensation("$225,000 - $250,000 annual base salary")
    qualified, reason, location_verified, fresh = hard_qualification(
        title="Chief Financial Officer", location="Atlanta, GA (Hybrid)", country_code="US", workplace_type="hybrid",
        compensation=comp, source_updated_at=datetime.now(timezone.utc), observed_at=datetime.now(timezone.utc),
        targets=["Chief Financial Officer"], min_hourly_rate=100, min_annual_base=208000, hybrid_zip="30642",
    )
    assert qualified is True
    assert location_verified and fresh
    assert "commute confirmation" in reason


def test_rejects_non_us_country_even_when_remote_location_has_two_letter_code():
    assert is_us_role("Remote - UK", "GB", "remote") is False


def test_missing_source_date_is_not_treated_as_fresh():
    assert is_fresh(None, datetime.now(timezone.utc)) is False
