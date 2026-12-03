# SEC Trigger Leads (added 2026-11-08)

The command center searches SEC filings every weekday morning (and on demand via
**SEC trigger leads → Run SEC trigger scan**) for companies that need senior finance help now:

| Trigger | Source | Weight |
|---|---|---|
| Non-reliance / restatement | 8-K Item 4.02 | highest |
| Auditor change | 8-K Item 4.01 | high |
| CFO departure / interim CFO | 8-K Item 5.02 | high |
| Late filing | NT 10-K / NT 10-Q | high |
| De-SPAC / shell-status change | 8-K Item 5.06 | medium |
| New registration | S-1, Form 10, Reg A | low |
| Going-concern doubt, material weakness | 10-K / 10-Q text | adds weight only |

The target scope is **small and mid-size public operating companies**. Accelerated filers,
non-accelerated filers, and smaller-reporting companies are eligible; unknown filer status
is retained for manual verification. These SEC filer categories are targeting proxies,
not measured revenue or market capitalization. The existing scanner already permitted
accelerated filers; the December 3 update makes that scope explicit rather than inventing
an arbitrary financial-size cutoff.

* Large accelerated filers, funds/trusts, pre-merger SPACs and `TRIGGER_EXCLUDE_CIKS` are skipped.
* Leads land in Account Radar (ownership `public`) with filing links, the latest proxy (CEO and
  audit chair), 10-K/10-Q links, and a call brief written for the specific trigger.
* Auditors named in Item 4.01 filings become **Referral partners** (small PCAOB firms ranked above
  national firms).
* Matches come from EDGAR full-text search. Always read the filing before calling.

Other changes in this release:
* Senior finance titles (CFO, CAO, Controller, VP Finance, Head of Finance, SEC reporting, Treasurer)
  get a 14-day freshness window. Unknown pay, an undisclosed date or an on-site Georgia location
  route them to **Pay to verify** with the open question stated, instead of excluding them.
* Adzuna: eight saved searches switch on automatically once `ADZUNA_APP_ID`/`ADZUNA_APP_KEY` are set.
  Adzuna's *predicted* salaries are no longer treated as verified pay.
* Gmail status now performs a real sign-in check instead of only checking that settings exist.
* The Branch Insurance board is retired, and the duplicate Armada source is paused.
* Fixed: the Celery worker never started (kombu/redis version conflict), so no scheduled task had
  ever run. Fixed: the dashboard returned 502 after the API container was recreated.

## December 3 follow-up: complete configured coverage and background progress

On-demand scans now start in the existing Celery worker and return immediately to the browser. The dashboard polls a durable PostgreSQL job record for progress and recovers that same active job after a page reload. Duplicate starts and the daily scheduled scan join an existing queued/running job instead of issuing simultaneous SEC scans.

The default scan enriches **all candidate companies**, not just the first 400. Busy single-day search results are paginated through their actual totals rather than stopping after two pages; overloaded multi-day windows are still split into non-overlapping date ranges. The small per-query budget that repeatedly truncated CFO-departure searches has been replaced with a larger completion-oriented safety ceiling. True upstream failures, non-advancing pagination, SEC result-window limits, and global safety-budget exhaustion remain visible as incomplete coverage. No partial scan is relabeled successful to hide a problem.

The primary metrics show **Latest SEC check** and **Filings checked (latest run)** from the same latest result. A fresh partial/error run therefore has its own current date and counts, rather than the old November 27 success date/counts. Recorded successful history remains available separately. A successful run means the configured trigger queries, date windows, and candidate processing completed; it does not mean every possible SEC filing or company was searched.

The new routes are `POST /api/triggers/scan/start` (202 accepted) and `GET /api/triggers/scan/status`. The legacy synchronous `POST /api/triggers/scan` remains available with duplicate-run protection, but the dashboard uses the background route. Job progress/results are durable; account and signal writes remain additive. Worker interruption or queue failure is reported honestly and never resets existing leads.

Pagination now uses SEC's supported `sort=desc`, which the live service expands to filing date descending plus document ID descending. The document-ID tie-breaker prevents relevance-score ties from moving rows across page boundaries. Every completed window must reconcile its distinct returned row IDs to SEC's exact reported total. An intermittent overlap can be recovered with up to three bounded passes; an unreconciled count, changed total, failed shard or timed-out search remains incomplete. The exact November 16 late-filing day was verified three consecutive times in the final built image: 125 distinct matches, no errors.
