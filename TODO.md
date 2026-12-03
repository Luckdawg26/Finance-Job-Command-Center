# Finance Job Command Center — Delivery Outcomes

- [x] **Make Windows upgrades reliably replace the running local build.** Provide a one-click updater that validates its own release files, merges code into `C:\Users\mluck\Downloads\finance-job-command-center`, preserves `.env`, `data\local`, and databases, confirms that the Account Radar marker was copied, then forces Docker to rebuild and recreate services from the updated project directory.

- [x] **Show refresh and discovery timestamps.** Make the dashboard show the browser’s latest data refresh time and the server’s latest completed source-discovery time, using clear local-time labels so a stale screen is evident without relying on a temporary success toast.

- [x] **Make Configure SEC Watch a working setup flow.** When SEC Watch is not locally configured, the dashboard must open a clear setup panel rather than only display a transient message. Provide the exact `.env` variables, a guided PowerShell helper, a status refresh action, and plain explanation that a source-cited user agent and restart are required before syncing public filings.

- [x] **Let users add ATS sources from a public careers URL.** Accept a Greenhouse, Lever, or Ashby public board URL, detect and normalize its board token or site slug, and show clear in-app guidance for locating identifiers. Retain direct identifier entry and never scrape LinkedIn or Indeed.

- [x] **Deliver a researched 20-company Account Radar catalog.** Create a local, one-click import of twenty source-linked US target accounts selected for CFO-advisory relevance. Prepopulate public website, ticker/CIK where applicable, headquarters, industry, ownership, transparent score inputs, target service, research-stage next action, and a factual public-context note. Keep contacts blank and label every entry as a research lead, not a claim that a company has a finance problem.

- [x] **Surface immediate, reviewable opportunities rather than only zero-count tiles.** Give the dashboard a clear action path to catalog-install, targeted source discovery, Account Radar research, source health, and detailed screening results. Preserve verified compensation, user review, and no-send/no-submit rules.

- [x] **Create an Account Radar and daily Call Queue.** Support local-only target-company records with transparent fit scores, target service, outreach stage, next action, notes, and user-entered contacts. Show a prioritized Call this week list and a clear account detail workspace; the system must never send an email, place a call, or post a message.

- [x] **Add source-cited company-signal monitoring.** Allow a user to watch selected public companies by ticker/CIK; ingest only public SEC filing metadata through a configured SEC-compliant user-agent; classify reviewable filing signals; retain filing URLs and dates; and provide a manual sync plus scheduled-watch support without making unsupported claims.

- [x] **Add Ashby and prepare optional Adzuna coverage.** Ingest public Ashby job boards with published dates, workplace details, application URLs, and disclosed compensation when available. Add an optional Adzuna source type that requires local API credentials and treats aggregator results as leads until primary-employer details are verified. Preserve source health and reduce duplicate URL-based listings across feeds.

- [x] **Create review-controlled outreach briefs.** Generate a sourced account brief with call opener, discovery questions, likely objection framing, follow-up draft, and activity log. Permit manual recording of calls, emails, outcomes, and next steps, but do not automate sending or external contact actions.

- [x] **Make dashboard metrics drill into their underlying roles.** Each top-line category—Ready for review, Pay to verify, Matched below 80%, Manually applied, and Excluded by rules—must be clickable, open a focused result list with the category count and precise screening/status detail, allow a user to open any role’s full review drawer, and offer a clear return to the broader dashboard.

- [x] **Enforce non-bypassable screening and local privacy boundaries.** Potential roles cannot be advanced, prepared, displayed as response packets, or marked applied until verified compensation exists. Non-US and undated roles remain excluded; only high-fit pay-unknown roles enter the potential lane. The dashboard binds to `127.0.0.1` only, and Gmail alerts store only sender/subject/timestamp/link metadata rather than full message bodies.

- [x] **Eliminate manual token hunting with a verified starter catalog.** Seed and repair a curated set of verified public Greenhouse and Lever boards from one dashboard action, preserve source health/error detail, and avoid requiring Mark to identify board tokens or site slugs manually for the initial operating set.

- [x] **Add a separate Potential — pay to verify lane.** Keep the verified-pay review queue at the agreed `$100/hour` or `$208,000` threshold. Surface otherwise strong, fresh, US-eligible roles with missing or ambiguous compensation in a clearly non-qualified potential lane; show their pay-verification reason and do not prepare, submit, or represent them as qualified until Mark reviews the terms.

- [x] **Add privacy-scoped Gmail job-alert intake.** Provide optional local Gmail IMAP configuration that reads only a user-created label, not the broader inbox, from credentials stored only in the local `.env`. Extract job-alert links and context into the opportunity pipeline, with a visible configuration/readiness state and a manual sync control; no email is sent and no application is submitted.

- [x] **Make manual discovery visibly complete and self-diagnosing.** The **Run discovery** button must perform an immediate source refresh rather than merely queue background work, reload the dashboard, and report fetched, successful, failed, and excluded posting counts. Each source must visibly show its latest sync state, timestamp, and any error instead of remaining at `Never` without an explanation.

- [x] **Allow correction of source identifiers without database work.** Add an in-app edit path for existing sources so a user can replace an accidental descriptive label with the exact Greenhouse board token or Lever site slug. The source form must clearly show examples such as `armada` and `crowdhealth` and state that the identifier is not a descriptive label.

- [x] **Expose screening evidence rather than hiding all excluded jobs.** Keep hard qualification gates intact, but display a count and a concise screening log of recently excluded postings with their exact exclusion reason so an empty review queue can be distinguished from a non-functioning source connection.

- [x] **Deliver a Windows Docker Desktop application.** Provide a Docker Compose stack with a React dashboard, FastAPI API, PostgreSQL, Redis, Celery worker, and scheduled discovery process; document a local `docker compose up --build` launch path and health checks.

- [x] **Seed and manage Mark Lucky’s candidate profile.** Support resume upload and editable fields for target titles, US work authorization, notice period, standard application answers, LinkedIn/website, minimum compensation, ZIP 30642, and 70-mile hybrid radius. Keep personal data local and out of source control.

- [x] **Discover and normalize eligible public listings.** Ingest public Greenhouse and Lever boards plus manual job URL/CSV imports. Capture title, company, apply URL, location, work arrangement, description, source date, salary/rate text, and source metadata. Refresh enabled sources on a user-controlled schedule and on demand.

- [x] **Enforce hard qualification gates before matching.** Accept only US roles that are fully remote or hybrid within 70 miles of ZIP 30642 when location can be resolved; accept only verified compensation at or above $100/hour or $208,000 annual base equivalent; exclude stale postings and preserve a clear audit reason for every exclusion.

- [x] **Score and tailor qualified work.** Match against Mark Lucky’s CFO, public-company reporting, SEC, capital-markets, financing, restructuring, M&A, governance, SOX, cash-management, and FP&A experience. Move jobs scoring 80% or higher into Pending Review, and generate a tailored cover letter, tailored bullet plan, and standard-question draft when an LLM API key is configured.

- [x] **Provide a review-first application workspace.** Show a Kanban pipeline of Discovered, Matched, Pending Review, Applied, Rejected, and Interview. Provide a job-detail scorecard, editable prepared materials, a direct apply URL, and a downloadable application packet. The system must never make a final external submission without Mark’s explicit confirmation.

- [x] **Supply guarded ATS draft-fill support.** Include no-submit Playwright adapters for standard Greenhouse and Lever fields. Stop for CAPTCHAs, unknown questions, authentication, or any final submission step; record an audit log and screenshot reference rather than bypassing safeguards.

- [x] **Complete target-machine Docker validation.** Deployed and verified on Windows Docker Desktop on December 3, 2026. API and worker checks, production builds, 118 backend tests, and 24 frontend tests passed. The final live SEC scan completed all configured query/date windows and 836/836 candidates with no reported errors; the dashboard displayed the current successful completion time. Local settings, database records, and application volumes were preserved.
