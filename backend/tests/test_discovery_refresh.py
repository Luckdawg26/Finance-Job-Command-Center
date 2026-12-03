from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database import Base
from app.models import ApplicationDraft, CandidateProfile, Job, JobSource
from app.connectors.base import NormalizedJob
from app.services import discovery


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        session.add(CandidateProfile(full_name="Test", target_titles=["Controller", "CFO"], skills=["SEC", "SOX"]))
        session.commit()
        yield session
    engine.dispose()


def item(age=1, pay="", external_id="one"):
    return NormalizedJob(external_id=external_id, company="Acme", title="Controller", apply_url=f"https://example.test/{external_id}",
        location_text="Remote - United States", workplace_type="remote", country_code="US", description_html="",
        description_text="SEC SOX public company CFO capital markets", salary_text=pay, salary_min=None, salary_max=None,
        salary_interval=None, source_updated_at=datetime.now(timezone.utc) - timedelta(days=age), raw_payload={})


def test_stale_unknown_pay_senior_role_explains_age_not_only_pay(db):
    job = discovery.persist_normalized_job(db, None, item(age=25))
    assert job.qualification_status == "excluded"
    assert "14-day" in job.qualification_reason
    assert "older" in job.qualification_reason


def test_fresh_high_fit_unknown_pay_goes_to_review_lane(db, monkeypatch):
    monkeypatch.setattr(discovery, "score_job", lambda *args: (80, {"strengths": [], "caveats": []}))
    job = discovery.persist_normalized_job(db, None, item())
    assert job.qualification_status == "potential"
    assert not job.compensation_verified
    assert job.application is None


@pytest.mark.parametrize("state", ["applied", "interview", "rejected"])
def test_refresh_preserves_human_state_and_draft(db, state):
    posting = item(age=25)
    job = Job(source_id=None, external_id=posting.external_id, title=posting.title, apply_url=posting.apply_url,
              qualification_status=state)
    job.application = ApplicationDraft(state=state, cover_letter="Human edited", reviewer_notes="Keep this")
    db.add(job)
    db.commit()
    refreshed = discovery.persist_normalized_job(db, None, posting)
    assert refreshed.qualification_status == state
    assert refreshed.application.state == state
    assert refreshed.application.cover_letter == "Human edited"
    assert refreshed.application.reviewer_notes == "Keep this"


def test_refresh_does_not_regenerate_existing_review_draft(db, monkeypatch):
    monkeypatch.setattr(discovery, "score_job", lambda *args: (90, {"strengths": [], "caveats": []}))
    monkeypatch.setattr(discovery, "build_materials", lambda *args: {"cover_letter": "New", "resume_bullet_plan": [], "question_answers": {}, "mode": "test"})
    posting = item(pay="$250,000 annual salary")
    job = discovery.persist_normalized_job(db, None, posting)
    job.application.cover_letter = "Human edit"
    job.application.reviewer_notes = "Do not overwrite"
    db.commit()
    monkeypatch.setattr(discovery, "build_materials", lambda *args: pytest.fail("Existing draft regenerated"))
    refreshed = discovery.persist_normalized_job(db, None, posting)
    assert refreshed.application.cover_letter == "Human edit"
    assert refreshed.application.reviewer_notes == "Do not overwrite"


def test_sync_counts_new_unchanged_and_changed_without_duplicate_jobs(db, monkeypatch):
    source = JobSource(name="Test source", source_type="ashby", identifier="test", enabled=True)
    db.add(source)
    db.commit()
    posting = item(age=25)
    async def fake_fetch(_source):
        return [posting]
    monkeypatch.setattr(discovery, "_fetch_source", fake_fetch)
    first = discovery.sync_source(db, source)
    assert first["new"] == 1 and first["excluded"] == 1
    second = discovery.sync_source(db, source)
    assert second["unchanged"] == 1 and second["new"] == 0
    posting.description_text += " updated description"
    third = discovery.sync_source(db, source)
    assert third["updated"] == 1
    assert len(db.scalars(select(Job)).all()) == 1
