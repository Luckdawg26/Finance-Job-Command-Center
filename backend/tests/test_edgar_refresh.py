"""Deterministic offline SEC refresh regression tests (no SEC network or production DB)."""
import json
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.database import Base
from app.models import Account, AccountContact, AccountSignal, AuditEvent, OutreachActivity
from app.services import edgar_triggers as sec


TODAY = date(2026, 12, 3)


@pytest.fixture
def settings():
    return Settings(_env_file=None, sec_watch_enabled=True,
                    sec_user_agent="Offline tests test@example.invalid", trigger_exclude_ciks="1082733")


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine, autoflush=False, expire_on_commit=False) as session:
        yield session
    engine.dispose()


@pytest.fixture
def pauses(monkeypatch):
    recorded = []
    monkeypatch.setattr(sec.time, "sleep", recorded.append)
    return recorded


def mock_client(monkeypatch, settings, handler):
    real_client = httpx.Client
    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(sec.httpx, "Client", lambda **kwargs: real_client(transport=transport, **kwargs))
    return sec.EdgarClient(settings)


@pytest.mark.parametrize("status", [408, 429, 500, 502, 503, 504])
def test_transient_http_status_retries_with_backoff(monkeypatch, settings, pauses, status):
    attempts = []

    def handler(request):
        attempts.append(request)
        return httpx.Response(status if len(attempts) < 3 else 200, json={"ok": True})

    client = mock_client(monkeypatch, settings, handler)
    try:
        assert client.get(sec.EFTS_URL).json() == {"ok": True}
        assert client.requests == len(attempts) == 3
        assert pauses == [sec.REQUEST_PAUSE, 1.0, sec.REQUEST_PAUSE, 2.0, sec.REQUEST_PAUSE]
        assert attempts[0].headers["User-Agent"] == settings.sec_user_agent
    finally:
        client.close()


@pytest.mark.parametrize("error_class", [httpx.ConnectError, httpx.ReadTimeout, httpx.RemoteProtocolError])
def test_transport_failures_retry_and_recover(monkeypatch, settings, pauses, error_class):
    attempts = []

    def handler(request):
        attempts.append(request)
        if len(attempts) < 3:
            raise error_class("simulated transport failure", request=request)
        return httpx.Response(200, json={"ok": True})

    client = mock_client(monkeypatch, settings, handler)
    try:
        assert client.get(sec.EFTS_URL).status_code == 200
        assert client.requests == 3
        assert 1.0 in pauses and 2.0 in pauses
    finally:
        client.close()


@pytest.mark.parametrize("failure", ["500", "transport"])
def test_retry_exhaustion_is_bounded(monkeypatch, settings, pauses, failure):
    def handler(request):
        if failure == "transport":
            raise httpx.ReadTimeout("still unavailable", request=request)
        return httpx.Response(500)

    client = mock_client(monkeypatch, settings, handler)
    expected = httpx.ReadTimeout if failure == "transport" else httpx.HTTPStatusError
    try:
        with pytest.raises(expected):
            client.get(sec.EFTS_URL)
        assert client.requests == sec.MAX_ATTEMPTS
        assert pauses.count(sec.REQUEST_PAUSE) == sec.MAX_ATTEMPTS
    finally:
        client.close()


def test_non_transient_http_error_is_not_retried(monkeypatch, settings, pauses):
    client = mock_client(monkeypatch, settings, lambda request: httpx.Response(403))
    try:
        with pytest.raises(httpx.HTTPStatusError):
            client.get(sec.EFTS_URL)
        assert client.requests == 1
    finally:
        client.close()


@pytest.mark.parametrize("header", ["999999", "Infinity", "Fri, 01 Jan 9999 00:00:00 GMT"])
def test_retry_after_is_clamped(monkeypatch, settings, pauses, header):
    attempts = []

    def handler(request):
        attempts.append(request)
        return httpx.Response(429 if len(attempts) == 1 else 200, headers={"Retry-After": header})

    client = mock_client(monkeypatch, settings, handler)
    try:
        client.get(sec.EFTS_URL)
        assert max(pauses) == sec.MAX_RETRY_AFTER
        assert client.requests == 2
    finally:
        client.close()


@pytest.mark.parametrize("header", ["-99", "not a date", "Thu, 01 Jan 1970 00:00:00 GMT"])
def test_bad_or_past_retry_after_does_not_remove_backoff(header):
    response = httpx.Response(503, headers={"Retry-After": header})
    assert sec.EdgarClient._retry_delay(response, 1) == 2.0


def test_time_and_total_request_budgets_stop_before_new_requests(monkeypatch, settings, pauses):
    client = mock_client(monkeypatch, settings, lambda request: httpx.Response(200))
    try:
        client.deadline = sec.time.monotonic() - 1
        with pytest.raises(sec.ScanBudgetExceeded, match="time budget"):
            client.get(sec.EFTS_URL)
        assert client.requests == 0
        client.deadline = sec.time.monotonic() + 100
        client.requests = sec.MAX_SCAN_REQUESTS
        with pytest.raises(sec.ScanBudgetExceeded, match="request budget"):
            client.get(sec.EFTS_URL)
        assert client.requests == sec.MAX_SCAN_REQUESTS
    finally:
        client.close()


def test_retry_loop_obeys_query_request_ceiling(monkeypatch, settings, pauses):
    client = mock_client(monkeypatch, settings, lambda request: httpx.Response(500))
    try:
        with pytest.raises(sec.ScanBudgetExceeded, match="search/query request budget"):
            client.get(sec.EFTS_URL, request_limit=2)
        assert client.requests == 2
    finally:
        client.close()


def test_redirects_are_counted_paced_and_budgeted(monkeypatch, settings, pauses):
    def handler(request):
        if request.url.path != "/finished":
            return httpx.Response(302, headers={"Location": "/finished"})
        return httpx.Response(200, json={"ok": True})

    client = mock_client(monkeypatch, settings, handler)
    try:
        assert client.get(sec.EFTS_URL).json() == {"ok": True}
        assert client.requests == 2
        assert pauses == [sec.REQUEST_PAUSE, sec.REQUEST_PAUSE]
        with pytest.raises(sec.ScanBudgetExceeded, match="search/query request budget"):
            client.get(sec.EFTS_URL, request_limit=client.requests + 1)
        assert client.requests == 3  # the budget blocks the redirect before it is sent
    finally:
        client.close()


@pytest.mark.parametrize("redirect", [False, True])
def test_trickling_response_body_obeys_deadline(monkeypatch, settings, redirect):
    now = [0.0]
    closed = []
    monkeypatch.setattr(sec.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(sec.time, "sleep", lambda seconds: now.__setitem__(0, now[0] + seconds))

    class SlowStream(httpx.SyncByteStream):
        def __iter__(self):
            now[0] += 1
            yield b"first chunk"
            now[0] += 10
            yield b"second chunk after deadline"

        def close(self):
            closed.append(True)

    def handler(request):
        return httpx.Response(302 if redirect else 200, stream=SlowStream(),
                              headers={"Location": "/finished"} if redirect else {})

    client = mock_client(monkeypatch, settings, handler)
    client.deadline = 5.0
    try:
        with pytest.raises(sec.ScanBudgetExceeded, match="time budget"):
            client.get(sec.EFTS_URL)
        assert client.requests == 1
        assert closed  # budget exits close both final and redirect response streams
    finally:
        client.close()


def row(number=1, filed=TODAY, *, item="4.02", doc="a.htm"):
    accession = f"0000000001-26-{number:06d}"
    return {"_id": f"{accession}:{doc}", "_source": {
        "adsh": accession, "ciks": [str(number)], "display_names": [f"Company {number} (CIK {number})"],
        "file_date": filed.isoformat(), "form": "8-K", "items": [item], "sics": ["7372"], "biz_states": ["GA"],
    }}


def payload(rows, total=None):
    return {"hits": {"total": {"value": len(rows) if total is None else total, "relation": "eq"}, "hits": rows}}


class ScriptedEdgar:
    def __init__(self, handler):
        self.handler = handler
        self.requests = 0
        self.calls = []
        self.closed = False

    def get(self, url, params=None, *, request_limit=None):
        if request_limit is not None and self.requests >= request_limit:
            raise sec.ScanBudgetExceeded(f"SEC search/query request budget exhausted ({request_limit} requests)")
        self.requests += 1
        self.calls.append((url, dict(params or {})))
        data = self.handler(url, params or {})
        return httpx.Response(200, json=data, request=httpx.Request("GET", url))

    def close(self):
        self.closed = True


def server_error(status=500):
    request = httpx.Request("GET", sec.EFTS_URL)
    response = httpx.Response(status, request=request)
    return httpx.HTTPStatusError(f"HTTP {status}: simulated SEC failure", request=request, response=response)


def test_truncated_multi_day_window_splits_and_deduplicates():
    trigger = sec.Trigger("test", "Test", "8-K", ("q1", "q2"), 10, 20, days=3)

    def handler(url, params):
        if params["startdt"] != params["enddt"]:
            return payload([row(1), row(1, doc="duplicate.htm")], total=250)
        return payload([row(1), row(2)])

    client = ScriptedEdgar(handler)
    result = sec.search_trigger(client, trigger, TODAY)
    assert sorted(hit.cik for hit in result) == ["0000000001", "0000000002"]
    assert result.errors == []
    assert result.scope["windows_split"] > 0
    assert result.scope["windows_completed"] == 8  # four days, two queries
    assert all(params["from"] == 0 for _, params in client.calls)
    assert not result.scope["partial"]


def test_failed_multi_day_window_recovers_by_non_overlapping_date_split():
    trigger = sec.Trigger("test", "Test", "8-K", ("q",), 10, 20, days=3)

    def handler(url, params):
        if params["startdt"] != params["enddt"]:
            raise server_error()
        return payload([row(1)])

    client = ScriptedEdgar(handler)
    result = sec.search_trigger(client, trigger, TODAY)
    dates = [params["startdt"] for _, params in client.calls if params["startdt"] == params["enddt"]]
    assert sorted(dates) == [(TODAY - timedelta(days=offset)).isoformat() for offset in range(3, -1, -1)]
    assert len(result) == 1
    assert result.errors == []  # fully recovered coverage is a success, not an artificial partial
    assert result.scope["windows_split"] == 3


def test_failed_query_preserves_hits_and_runs_other_queries():
    trigger = sec.Trigger("test", "Test", "8-K", ("good", "bad", "also-good"), 10, 20, days=0)

    def handler(url, params):
        if params["q"] == "bad":
            raise server_error()
        return payload([row(1 if params["q"] == "good" else 2)])

    client = ScriptedEdgar(handler)
    result = sec.search_trigger(client, trigger, TODAY)
    assert len(result) == 2
    assert len(result.errors) == 1
    assert "HTTP 500" in result.errors[0] and "bad" in result.errors[0]
    assert result.scope["partial"]
    assert [params["q"] for _, params in client.calls] == ["good", "bad", "also-good"]


def test_daily_more_than_200_rows_fetches_all_pages():
    trigger = sec.Trigger("test", "Test", "8-K", ("q",), 10, 20, days=0)
    rows = [row(number) for number in range(1, 352)]
    client = ScriptedEdgar(lambda url, params: payload(rows[params["from"]:params["from"] + sec.PAGE_SIZE], total=len(rows)))
    result = sec.search_trigger(client, trigger, TODAY)
    assert len(result) == 351
    assert [params["from"] for _, params in client.calls] == [0, 100, 200, 300]
    assert all(params["sort"] == "desc" for _, params in client.calls)
    assert not result.scope["partial"] and result.errors == []
    assert result.scope["windows_completed"] == result.scope["queries_completed"] == 1
    assert result.scope["query_coverage"][0]["days_completed"] == 1


def test_transient_boundary_overlap_recovers_missing_unique_rows():
    trigger = sec.Trigger("test", "Test", "8-K", ("q",), 10, 20, days=0)
    passes = [0]

    def handler(url, params):
        if params["from"] == 0:
            passes[0] += 1
            return payload([row(n) for n in range(1, 101)], total=125)
        # First pass repeats row 100 and misses 125. The next pass recovers it.
        numbers = range(100, 125) if passes[0] == 1 else range(101, 126)
        return payload([row(n) for n in numbers], total=125)

    client = ScriptedEdgar(handler)
    result = sec.search_trigger(client, trigger, TODAY)
    assert [p["from"] for _, p in client.calls] == [0, 100, 0, 100]
    assert len(result) == 125 and result.errors == []
    assert result.scope["pagination_recovery_passes"] == 1
    assert result.scope["query_coverage"][0]["complete"]


def test_reshuffled_pages_complete_only_when_unique_count_equals_total():
    trigger = sec.Trigger("test", "Test", "8-K", ("q",), 10, 20, days=0)
    passes = [0]

    def handler(url, params):
        if params["from"] == 0:
            passes[0] += 1
            numbers = range(1, 101) if passes[0] == 1 else range(26, 126)
        else:
            numbers = range(76, 101)  # same tail, even on the recovery pass
        return payload([row(n) for n in numbers], total=125)

    result = sec.search_trigger(ScriptedEdgar(handler), trigger, TODAY)
    assert len(result) == 125 and not result.scope["partial"]
    assert result.scope["pagination_recovery_passes"] == 1


def test_persistent_overlap_is_bounded_and_cannot_be_success():
    trigger = sec.Trigger("test", "Test", "8-K", ("q",), 10, 20, days=0)
    client = ScriptedEdgar(lambda url, p: payload([row(n) for n in (range(1, 101) if p["from"] == 0 else range(100, 125))], total=125))
    result = sec.search_trigger(client, trigger, TODAY)
    assert len(result) == 124
    assert client.requests == 2 * sec.MAX_PAGINATION_PASSES
    assert result.scope["partial"] and result.scope["windows_completed"] == 0
    assert "124 unique of 125" in result.errors[0]


def test_cfo_terminated_query_finishes_more_than_twenty_requests():
    trigger = sec.TRIGGER_BY_KEY["cfo_departure"]

    def handler(url, params):
        if "terminated" not in params["q"]:
            return payload([])
        filed = date.fromisoformat(params["enddt"])
        number = (TODAY - filed).days + 1
        return payload([row(number, filed, item="5.02")],
                       total=201 if params["startdt"] != params["enddt"] else 1)

    client = ScriptedEdgar(handler)
    result = sec.search_trigger(client, trigger, TODAY)
    assert sum("terminated" in params["q"] for _, params in client.calls) > 20
    assert len(result) == trigger.days + 1
    assert result.errors == [] and not result.scope["partial"]
    assert result.scope["query_request_budget"] is None
    assert result.scope["queries_completed"] == len(trigger.queries)
    assert all(coverage["complete"] and coverage["days_completed"] == trigger.days + 1
               for coverage in result.scope["query_coverage"])


@pytest.mark.parametrize("total,expected_partial", [(300, False), (301, True)])
def test_efts_result_window_is_respected_and_limit_is_honest(monkeypatch, total, expected_partial):
    monkeypatch.setattr(sec, "EFTS_MAX_RESULT_WINDOW", 300)
    trigger = sec.Trigger("test", "Test", "8-K", ("heavy", "light"), 10, 20, days=0)

    def handler(url, params):
        if params["q"] == "light":
            return payload([row(999)])
        return payload([row(number) for number in range(params["from"] + 1, params["from"] + 101)], total=total)

    client = ScriptedEdgar(handler)
    result = sec.search_trigger(client, trigger, TODAY)
    assert len(result) == 301
    assert [params["from"] for _, params in client.calls if params["q"] == "heavy"] == [0, 100, 200]
    assert all(params["from"] + params["size"] <= 300 for _, params in client.calls)
    assert result.scope["partial"] is expected_partial
    assert result.scope["query_coverage"][1]["complete"]
    if expected_partial:
        assert result.scope["truncated_windows"] == 1
        assert any("EFTS maximum result window" in error for error in result.errors)
    else:
        assert result.errors == []


@pytest.mark.parametrize("failure", ["repeated", "empty", "timed_out", "shards", "changed_total"])
def test_incomplete_daily_pages_terminate_and_retain_fetched_rows(failure):
    trigger = sec.Trigger("test", "Test", "8-K", ("q",), 10, 20, days=0)
    first_rows = [row(number) for number in range(1, 101)]

    def handler(url, params):
        if not params["from"]:
            data = payload(first_rows, total=250)
        elif failure == "empty":
            data = payload([], total=250)
        elif failure == "repeated":
            data = payload(list(reversed(first_rows)), total=250)
        else:
            data = payload([row(101)], total=251 if failure == "changed_total" else 250)
        if failure == "timed_out":
            data["timed_out"] = True
        if failure == "shards":
            data["_shards"] = {"failed": 1}
        return data

    client = ScriptedEdgar(handler)
    result = sec.search_trigger(client, trigger, TODAY)
    assert 1 <= client.requests <= (3 * sec.MAX_PAGINATION_PASSES if failure == "repeated" else 2)
    assert len(result) >= 100
    assert result.scope["partial"] and result.scope["windows_completed"] == 0
    assert result.scope["failed_windows"] == 1
    assert any("coverage" in error for error in result.errors)


@pytest.mark.parametrize("failure", ["timed_out", "shards", "empty"])
def test_incomplete_multi_day_payload_recovers_by_date_splitting(failure):
    trigger = sec.Trigger("test", "Test", "8-K", ("q",), 10, 20, days=3)

    def handler(url, params):
        if params["startdt"] == params["enddt"]:
            return payload([row((TODAY - date.fromisoformat(params["enddt"])).days + 1)])
        data = payload([] if failure == "empty" else [row(1)], total=1)
        if failure == "timed_out":
            data["timed_out"] = True
        if failure == "shards":
            data["_shards"] = {"failed": 1}
        return data

    result = sec.search_trigger(ScriptedEdgar(handler), trigger, TODAY)
    assert len(result) == 4
    assert result.scope["windows_split"] == 3
    assert result.scope["windows_completed"] == 4
    assert not result.scope["partial"] and result.errors == []


def test_short_pages_advance_by_actual_rows_without_skipping():
    trigger = sec.Trigger("test", "Test", "8-K", ("q",), 10, 20, days=0)
    rows = [row(number) for number in range(1, 8)]
    client = ScriptedEdgar(lambda url, params: payload(rows[params["from"]:params["from"] + 3], total=7))
    result = sec.search_trigger(client, trigger, TODAY)
    assert len(result) == 7 and not result.scope["partial"]
    assert [params["from"] for _, params in client.calls] == [0, 3, 6]


@pytest.mark.parametrize("total", [None, {"value": 10, "relation": "gte"}])
def test_missing_or_inexact_total_cannot_claim_complete(total):
    trigger = sec.Trigger("test", "Test", "8-K", ("q",), 10, 20, days=0)

    def handler(url, params):
        return {"hits": {"total": total, "hits": [row(1)] if not params["from"] else []}}

    client = ScriptedEdgar(handler)
    result = sec.search_trigger(client, trigger, TODAY)
    assert len(result) == 1 and result.scope["partial"]
    assert client.requests <= 2 and result.scope["windows_completed"] == 0


def test_global_search_budget_is_bounded_and_partial(monkeypatch):
    monkeypatch.setattr(sec, "MAX_SEARCH_REQUESTS", 2)
    trigger = sec.Trigger("test", "Test", "8-K", ("q", "unvisited"), 10, 20, days=20)
    client = ScriptedEdgar(lambda url, params: payload([row(1)], total=10000))
    result = sec.search_trigger(client, trigger, TODAY)
    assert client.requests == 2
    assert len(result) == 1
    assert result.scope["partial"]
    assert any("search request budget" in error for error in result.errors)
    assert any("remaining query/date coverage omitted" in error for error in result.errors)


def test_malformed_json_response_is_not_silent_complete():
    trigger = sec.Trigger("test", "Test", "8-K", ("q",), 10, 20, days=0)
    result = sec.search_trigger(ScriptedEdgar(lambda url, params: {"error": "unavailable"}), trigger, TODAY)
    assert not result
    assert result.scope["partial"]
    assert "invalid hits payload" in result.errors[0]


def hit(number=1, key="non_reliance"):
    return sec.Hit(sec.TRIGGER_BY_KEY[key], f"{number:010d}", f"Company {number}",
                   f"0000000001-26-{number:06d}", "8-K", TODAY, "4.02", "a.htm", ["7372"], ["GA"])


def search_result(hits=(), errors=()):
    result = sec.SearchResults()
    result.extend(hits)
    result.errors.extend(errors)
    result.scope = {"windows_completed": 1, "partial": bool(errors)}
    return result


def company_info(number):
    return {"name": f"Company {number}", "category": "Accelerated filer", "entity_type": "operating",
            "sic": "7372", "exchanges": ["NASDAQ"], "links": {}, "state": "GA"}


def patch_scan(monkeypatch, search, info=None, keys=("non_reliance",)):
    client = ScriptedEdgar(lambda url, params: {})
    monkeypatch.setattr(sec, "EdgarClient", lambda settings: client)
    monkeypatch.setattr(sec, "TRIGGERS", tuple(sec.TRIGGER_BY_KEY[key] for key in keys))
    monkeypatch.setattr(sec, "search_trigger", search)
    monkeypatch.setattr(sec, "_company_info", info or (lambda edgar, cik: company_info(int(cik))))
    return client


def test_partial_preserves_valid_leads_old_data_and_other_triggers(monkeypatch, settings, db):
    old = Account(name="Company 1", cik="0000000001", outreach_stage="contacted", notes="Keep my research",
                  next_action="Follow up", service_fit_score=34)
    unrelated = Account(name="Unrelated old account", outreach_stage="qualified")
    db.add_all([old, unrelated])
    db.flush()
    contact = AccountContact(account_id=old.id, name="Existing CFO", email="keep@example.invalid")
    signal = AccountSignal(account_id=old.id, source_type="manual", source_key="existing",
                           title="Existing manual signal")
    activity = OutreachActivity(account_id=old.id, activity_type="call", notes="Previous call")
    db.add_all([contact, signal, activity])
    db.commit()
    old_ids = old.id, unrelated.id, contact.id, signal.id, activity.id
    visited = []

    def search(client, trigger, today):
        visited.append(trigger.key)
        if trigger.key == "cfo_departure":
            raise server_error()
        return search_result([hit(1), hit(2), hit(3)], ["One SEC date window failed with HTTP 500; retained fetched filings"])

    def info(client, cik):
        if int(cik) == 3:
            raise httpx.ConnectError("simulated company lookup failure")
        return company_info(int(cik))

    client = patch_scan(monkeypatch, search, info, keys=("non_reliance", "cfo_departure"))
    result = sec.run_trigger_scan(db, settings, TODAY)
    assert result["status"] == "partial"
    assert result["created"] == 1 and result["updated"] == 1 and result["new_signals"] == 2
    assert result["enriched"] == 2
    assert result["enrichment_attempted"] == result["candidates_processed"] == 3
    assert result["skipped"]["company lookup failed"] == 1
    assert visited == ["non_reliance", "cfo_departure"]
    assert client.closed
    assert all(isinstance(error, str) for error in result["errors"])
    assert any("CIK 0000000003" in error for error in result["errors"])
    assert db.get(Account, old_ids[0]).outreach_stage == "contacted"
    assert db.get(Account, old_ids[0]).notes == "Keep my research"
    assert db.get(Account, old_ids[0]).next_action == "Follow up"
    assert db.get(Account, old_ids[0]).service_fit_score == 34
    assert db.get(Account, old_ids[1]).outreach_stage == "qualified"
    assert db.get(AccountContact, old_ids[2]).email == "keep@example.invalid"
    assert db.get(AccountSignal, old_ids[3]).source_key == "existing"
    assert db.get(OutreachActivity, old_ids[4]).notes == "Previous call"
    assert db.scalar(select(func.count()).select_from(Account)) == 3
    event = db.scalar(select(AuditEvent))
    assert event.event_type == "scan_partial"
    assert event.detail["errors"] == result["errors"]
    assert not result["scope"]["complete"]
    assert sec.last_scan(db) is None
    assert sec.last_attempt(db)["status"] == "partial"


def test_candidate_budget_truncation_is_partial(monkeypatch, settings, db):
    patch_scan(monkeypatch, lambda client, trigger, today: search_result([hit(1), hit(2)]))
    result = sec.run_trigger_scan(db, settings, TODAY, max_companies=1)
    assert result["status"] == "partial"
    assert result["candidates"] == 2 and result["selected"] == result["enriched"] == 1
    assert result["created"] == 1
    assert result["scope"]["candidate_truncated"]
    assert any("Candidate budget truncated" in error for error in result["errors"])
    assert db.scalar(select(AuditEvent)).event_type == "scan_partial"


def test_default_enriches_all_821_candidates_not_400(monkeypatch, settings, db):
    looked_up = []

    def info(client, cik):
        looked_up.append(cik)
        return company_info(int(cik))

    patch_scan(monkeypatch, lambda client, trigger, today: search_result([hit(number) for number in range(1, 822)]), info)
    result = sec.run_trigger_scan(db, settings, TODAY)
    assert result["status"] == "success" and result["errors"] == []
    assert result["candidates"] == result["selected"] == result["enriched"] == 821
    assert result["enrichment_attempted"] == result["candidates_processed"] == 821
    assert result["created"] == result["new_signals"] == len(looked_up) == 821
    assert len(set(looked_up)) == 821
    assert db.scalar(select(func.count()).select_from(Account)) == 821
    assert result["scope"]["candidate_budget"] is None
    assert not result["scope"]["candidate_truncated"]
    assert result["scope"]["complete"] and result["scope"]["enrichment_complete"]
    assert len(result["top"]) == 15
    assert datetime.fromisoformat(result["at"]).tzinfo is not None
    assert db.scalar(select(AuditEvent)).detail["at"] == result["at"]


@pytest.mark.parametrize("cap", [0, -1])
def test_explicit_zero_or_negative_cap_is_honestly_partial(monkeypatch, settings, db, cap):
    patch_scan(monkeypatch, lambda client, trigger, today: search_result([hit(1)]))
    result = sec.run_trigger_scan(db, settings, TODAY, max_companies=cap)
    assert result["status"] == "partial"
    assert result["candidates"] == 1
    assert result["selected"] == result["enriched"] == result["candidates_processed"] == 0
    assert result["scope"]["candidate_budget"] == 0
    assert result["scope"]["candidate_truncated"] and not result["scope"]["enrichment_complete"]


def test_progress_after_triggers_and_each_candidate_including_failures(monkeypatch, settings, db):
    updates = []

    def search(client, trigger, today):
        if trigger.key == "cfo_departure":
            raise server_error()
        return search_result([hit(number) for number in range(1, 5)])

    def info(client, cik):
        client.get(sec.SUBMISSIONS_URL.format(cik=cik))
        if int(cik) == 2:
            raise httpx.ConnectError("lookup failed")
        data = company_info(int(cik))
        if int(cik) == 3:
            data["category"] = "Large accelerated filer"
        return data

    patch_scan(monkeypatch, search, info, keys=("non_reliance", "cfo_departure"))
    save = sec._save_candidate

    def failed_save(session, candidate, today):
        if int(candidate.cik) == 4:
            raise RuntimeError("save failed")
        return save(session, candidate, today)

    monkeypatch.setattr(sec, "_save_candidate", failed_save)
    result = sec.run_trigger_scan(db, settings, TODAY, progress_callback=updates.append)
    for update in updates:
        json.dumps(update)
        assert {"phase", "trigger", "trigger_index", "triggers_total", "scanned_filings",
                "candidates_total", "candidates_processed", "sec_requests"} <= update.keys()
        assert update["triggers_total"] == 2
    search_updates = [update for update in updates if update["phase"] == "searching"]
    assert [update["trigger"] for update in search_updates] == ["non_reliance", "cfo_departure"]
    assert [update["trigger_index"] for update in search_updates] == [1, 2]
    assert all(update["scanned_filings"] == update["candidates_total"] == 4 for update in search_updates)
    candidate_updates = [update for update in updates if update["phase"] == "enriching"]
    assert [update["candidates_processed"] for update in candidate_updates] == [0, 1, 2, 3, 4]
    assert [update["sec_requests"] for update in candidate_updates] == [0, 1, 2, 3, 4]
    assert result["status"] == "partial" and result["created"] == 1
    assert result["enriched"] == 3 and result["candidates_processed"] == 4
    assert result["skipped"] == {"company lookup failed": 1, "large accelerated filer": 1,
                                  "account persistence failed": 1}
    assert updates[-1]["phase"] == "completed"
    assert updates[-1]["candidates_processed"] == updates[-1]["sec_requests"] == 4


def test_progress_callback_failure_does_not_discard_successful_work(monkeypatch, settings, db):
    patch_scan(monkeypatch, lambda client, trigger, today: search_result([hit(1)]))

    def failed_callback(update):
        raise RuntimeError("progress sink unavailable")

    result = sec.run_trigger_scan(db, settings, TODAY, progress_callback=failed_callback)
    assert result["status"] == "success" and result["created"] == 1
    assert result["candidates_processed"] == result["enriched"] == 1


def test_enrichment_budget_retains_committed_leads_and_accurate_counts(monkeypatch, settings, db):
    updates = []

    def info(client, cik):
        client.requests += 1
        return company_info(int(cik))

    client = patch_scan(monkeypatch, lambda client, trigger, today: search_result([hit(1), hit(2), hit(3)]), info)

    def check_budget():
        if client.requests >= 2:
            raise sec.ScanBudgetExceeded("SEC request budget exhausted (2 requests)")

    client.check_budget = check_budget
    result = sec.run_trigger_scan(db, settings, TODAY, progress_callback=updates.append)
    assert result["status"] == "partial" and result["created"] == 2
    assert result["selected"] == result["candidates"] == 3
    assert result["enriched"] == result["enrichment_attempted"] == result["candidates_processed"] == 2
    assert result["skipped"]["scan budget exhausted"] == 1
    assert not result["scope"]["enrichment_complete"]
    assert updates[-1]["candidates_processed"] == 2
    assert db.scalar(select(func.count()).select_from(Account)) == 2


def test_real_search_page_error_keeps_leads_and_remains_partial(monkeypatch, settings, db):
    trigger = sec.Trigger("non_reliance", "Test", "8-K", ("good", "bad"), 10, 20, days=0)

    def handler(url, params):
        if params.get("q") == "bad":
            raise server_error()
        return payload([row(1), row(2)])

    client = ScriptedEdgar(handler)
    monkeypatch.setattr(sec, "TRIGGERS", (trigger,))
    monkeypatch.setattr(sec, "EdgarClient", lambda settings: client)
    monkeypatch.setattr(sec, "_company_info", lambda client, cik: company_info(int(cik)))
    result = sec.run_trigger_scan(db, settings, TODAY)
    assert result["status"] == "partial" and result["created"] == result["new_signals"] == 2
    assert result["enriched"] == result["selected"] == 2
    coverage = result["scope"]["coverage"][trigger.key]
    assert coverage["queries_completed"] == 1
    assert [query["complete"] for query in coverage["query_coverage"]] == [True, False]
    assert not result["scope"]["complete"]
    assert db.scalar(select(AuditEvent)).event_type == "scan_partial"


def test_account_lookup_failure_does_not_lose_other_accounts(monkeypatch, settings, db):
    patch_scan(monkeypatch, lambda client, trigger, today: search_result([hit(1), hit(2), hit(3)]))
    original_find = sec._find_account

    def find(session, cik, name):
        if int(cik) == 2:
            raise RuntimeError("simulated account lookup failure")
        return original_find(session, cik, name)

    monkeypatch.setattr(sec, "_find_account", find)
    result = sec.run_trigger_scan(db, settings, TODAY)
    assert result["status"] == "partial" and result["created"] == 2
    assert result["new_signals"] == 2
    assert result["skipped"]["account persistence failed"] == 1
    assert any("Account lookup/save failed for CIK 0000000002" in error for error in result["errors"])
    assert db.scalar(select(func.count()).select_from(Account)) == 2
    assert db.scalar(select(AuditEvent)).event_type == "scan_partial"


def test_auditor_fetch_failure_retains_company_and_signal(monkeypatch, settings, db):
    patch_scan(monkeypatch, lambda client, trigger, today: search_result([hit(1, "auditor_change")]),
               keys=("auditor_change",))

    def failed_auditor(*args):
        raise server_error()

    monkeypatch.setattr(sec, "_extract_auditors", failed_auditor)
    result = sec.run_trigger_scan(db, settings, TODAY)
    assert result["status"] == "partial" and result["created"] == result["new_signals"] == 1
    assert result["partner_signals"] == 0
    assert any("Auditor lookup failed" in error for error in result["errors"])
    assert db.scalar(select(func.count()).select_from(Account)) == 1
    assert db.scalar(select(AuditEvent)).event_type == "scan_partial"


def test_success_is_additive_idempotent_and_completed_audit(monkeypatch, settings, db):
    patch_scan(monkeypatch, lambda client, trigger, today: search_result([hit(1)]))
    first = sec.run_trigger_scan(db, settings, TODAY)
    second = sec.run_trigger_scan(db, settings, TODAY)
    assert first["status"] == second["status"] == "success"
    assert first["errors"] == second["errors"] == []
    assert first["created"] == first["new_signals"] == 1
    assert second["created"] == second["new_signals"] == 0 and second["updated"] == 1
    assert db.scalar(select(func.count()).select_from(AccountSignal)) == 1
    assert all(event.event_type == "scan_completed" for event in db.scalars(select(AuditEvent)))
    assert sec.last_scan(db)["status"] == "success"
    assert first["scope"]["complete"]
    assert "Small-to-mid-size" in first["scope"]["filer_status"]


def test_unconfigured_client_failure_still_records_failed_audit(settings, db):
    disabled = Settings(_env_file=None, sec_watch_enabled=False, sec_user_agent="")
    result = sec.run_trigger_scan(db, disabled, TODAY)
    assert result["status"] == "error" and result["sec_requests"] == 0
    assert any("SEC access is not configured" in error for error in result["errors"])
    assert db.scalar(select(AuditEvent)).event_type == "scan_failed"
    assert sec.last_scan(db) is None
    assert sec.last_attempt(db)["status"] == "error"


def test_all_searches_failed_audits_error_and_continues(monkeypatch, settings, db):
    visited = []

    def failed(client, trigger, today):
        visited.append(trigger.key)
        raise server_error()

    patch_scan(monkeypatch, failed, keys=("non_reliance", "cfo_departure"))
    result = sec.run_trigger_scan(db, settings, TODAY)
    assert visited == ["non_reliance", "cfo_departure"]
    assert result["status"] == "error" and len(result["errors"]) == 2
    assert db.scalar(select(AuditEvent)).event_type == "scan_failed"


def test_last_success_is_not_replaced_by_failed_or_partial_attempt(db):
    base = datetime(2026, 12, 1, tzinfo=timezone.utc)
    rows = [
        AuditEvent(entity_type="sec_trigger_scan", entity_id="legacy", event_type="scan_completed",
                   detail={"created": 1}, created_at=base),
        AuditEvent(entity_type="sec_trigger_scan", entity_id="invalid-old-completed", event_type="scan_completed",
                   detail={"status": "error"}, created_at=base + timedelta(hours=1)),
        AuditEvent(entity_type="sec_trigger_scan", entity_id="partial", event_type="scan_partial",
                   detail={"status": "partial", "errors": ["SEC 500"]}, created_at=base + timedelta(hours=2)),
        AuditEvent(entity_type="sec_trigger_scan", entity_id="failed", event_type="scan_failed",
                   detail={"status": "error", "errors": ["Transport error"]}, created_at=base + timedelta(hours=3)),
        AuditEvent(entity_type="sec_trigger_scan", entity_id="unrelated", event_type="settings_changed",
                   detail={}, created_at=base + timedelta(hours=4)),
    ]
    db.add_all(rows)
    db.commit()
    assert sec.last_scan(db)["created"] == 1 and sec.last_scan(db)["status"] == "success"
    assert sec.last_attempt(db)["status"] == "error"
    assert sec.last_attempt(db)["errors"] == ["Transport error"]
    db.add(AuditEvent(entity_type="sec_trigger_scan", entity_id="new-success", event_type="scan_completed",
                      detail={"status": "success", "created": 5}, created_at=base + timedelta(hours=5)))
    db.commit()
    assert sec.last_scan(db)["created"] == sec.last_attempt(db)["created"] == 5


@pytest.mark.parametrize("category", ["Accelerated filer", "Non-accelerated filer", "Smaller reporting company", ""])
def test_small_to_mid_size_filer_statuses_are_accepted(category):
    info = {"name": "Operating Company", "category": category, "entity_type": "operating", "sic": "7372"}
    assert sec._excluded(info, [hit()], set(), "0000000001") is None


def test_large_accelerated_is_rejected_even_if_also_smaller_reporting():
    info = {"category": "Large accelerated filer; Smaller reporting company", "entity_type": "operating", "sic": "7372"}
    assert sec._excluded(info, [hit()], set(), "0000000001") == "large accelerated filer"


@pytest.mark.parametrize("updates,expected", [
    ({"entity_type": "fund"}, "entity type fund"),
    ({"entity_type": "investment"}, "entity type investment"),
    ({"sic": "6722"}, "fund / trust"),
    ({"sic": "6799"}, "fund / trust"),
    ({"name": "Example ETF Trust"}, "fund / trust"),
    ({"sic": "6770"}, "pre-merger blank-check company"),
])
def test_existing_fund_and_pre_spac_exclusions_remain(updates, expected):
    info = {"name": "Operating Company", "category": "Accelerated filer", "entity_type": "operating", "sic": "7372"}
    info.update(updates)
    assert sec._excluded(info, [hit()], set(), "0000000001") == expected


def test_own_cik_exclusion_and_despac_exception_remain():
    info = {"name": "Operating Company", "category": "Accelerated filer", "entity_type": "operating", "sic": "7372"}
    assert sec._excluded(info, [hit()], {"1082733"}, "0001082733") == "excluded by TRIGGER_EXCLUDE_CIKS"
    info["sic"] = "6770"
    assert sec._excluded(info, [hit(key="despac")], set(), "0000000001") is None
