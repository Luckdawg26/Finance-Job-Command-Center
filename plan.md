# Finance Job Command Center — Implementation Plan

## Objective

Build a self-hosted, Windows Docker Desktop application that helps Mark Lucky source, strictly screen, match, tailor, and prepare US finance and accounting opportunities. It must favor high-compensation Fractional CFO, interim CFO, senior finance, SEC, capital-markets, restructuring, M&A, and accounting-advisory work. The default operating model is review-first: no application is submitted without Mark's explicit final approval.

## Confirmed operating rules

- Target roles include Fractional CFO, Controller, FP&A Director, Senior Accounting Consultant, Technical Accounting Manager, plus the senior finance titles represented in Mark's resume.
- A listing with verified compensation of at least $100/hour or $208,000 annual base equivalent enters the verified review queue. User-approved high-fit roles with missing or ambiguous pay enter a separate **Potential — pay to verify** lane; they are never called qualified, never auto-submitted, and require a human verification step before preparing an application response.
- Roles must be US-based and either fully remote or hybrid. Hybrid opportunities are eligible only when their location can be resolved within 70 miles of ZIP 30642; unresolved hybrid locations are held for manual location review rather than auto-qualified.
- Public Greenhouse and Lever job boards plus manual job URL/CSV imports are in scope. A curated starter catalog prevents token-entry mistakes, and a privacy-scoped Gmail-label intake brings user-selected job-alert emails into the local opportunity queue. LinkedIn and Indeed are deliberately excluded from automated collection.
- Review-first is mandatory. Playwright may prefill supported standard ATS fields and capture a draft screenshot, but it cannot submit applications, evade access controls, or bypass CAPTCHAs.
- The application will also support consulting-client and executive-outreach discovery. An **Account Radar** tracks target companies independently of job listings, records dated public signals and manually supplied contacts, and keeps outreach in a user-controlled call queue. It must not scrape LinkedIn, Indeed, or logged-in services; no cold email, call, LinkedIn message, or application is sent automatically.
- Ashby’s documented public job-board API is in scope as an additional direct employer source. Adzuna is an optional broad-market source activated only when the user provides local API credentials. SEC filing monitoring is restricted to accounts the user elects to watch and must preserve the source filing link and signal date rather than making unsupported claims about a company.

## Technical approach

The application runs through Docker Compose on Windows Docker Desktop:

- **Frontend:** React, TypeScript, and Vite served through Nginx on `http://localhost:8080`.
- **Backend:** FastAPI and SQLAlchemy. It exposes a documented REST API and stores application data in PostgreSQL.
- **Workers:** Celery and Redis. A scheduled worker refreshes active public job sources every four hours; the dashboard also provides an immediate, synchronous Run Discovery action with source-by-source results.
- **Discovery:** Public Greenhouse and Lever adapters normalize title, company, location, description, salary text, apply URL, and source timestamp. A manual importer handles pasted JSON/CSV and direct job URLs. A Gmail IMAP intake reads only a user-designated local label using an app password stored in the local `.env` file; it never reads the full mailbox.
- **Screening:** Deterministic US-location, work-arrangement, freshness, title, and compensation checks run before matching. Hard failures remain in the audit log with their reason. A role whose only blocker is missing or ambiguous pay may be surfaced in the separate user-approved potential lane.
- **Matching and tailoring:** A local deterministic scorer runs without an API key. If an `OPENAI_API_KEY` is configured, the API adds a structured resume-to-job match analysis, tailored cover letter, tailored resume bullet plan, and standard-answer draft. The LLM never submits applications or chooses whether to send one.
- **ATS assistance:** Greenhouse and Lever draft-fill adapters are isolated under `automation/`. They are intentionally no-submit and stop on unsupported questions or CAPTCHA. The application exports a review packet and a direct apply link as a reliable fallback.
- **Account Radar:** New local Account, AccountSignal, AccountContact, and OutreachActivity records support target-company research, a reviewable call queue, manual contact notes, and an auditable action history. An Account Brief combines selected service-fit scores, dated signals, and user-entered context into a call opener, discovery questions, and an optional follow-up draft; it never sends anything.
- **Company signals:** A SEC monitor uses the account’s manually supplied ticker or CIK with a user-configured SEC-compliant user-agent. It retrieves only public filing metadata, classifies selected forms/items into transparent finance-leadership, transaction, financing, capital-markets, reporting, or reporting-risk signals, and links each signal to the underlying public filing. The same scheduled worker can run the account watch alongside ordinary job discovery.
- **Expanded discovery:** Ashby joins Greenhouse and Lever as a public ATS connector. Optional Adzuna searches use locally stored app credentials and are treated as broad-market leads until the primary employer source confirms relevant terms; URLs are normalized to reduce duplicate listings across feeds.

## Product and interaction design

**Design movement:** A high-signal operations console for executive search, influenced by premium deal-room dashboards rather than consumer job boards.

**Core principles:** Surface only decision-relevant detail, distinguish verified data from assumptions, keep approval status unmistakable, reduce every next action to one clear button, and make source health visible without technical troubleshooting.

**Color philosophy:** Ink navy and slate create calm control; warm gold identifies high-value opportunities; green signals verified qualification; muted red identifies a hard-filter failure without turning the interface into an alarm panel.

**Layout:** A compact navigation rail, a live qualification summary, an Account Radar and daily Call Queue, a Kanban-style job flow, and detail workspaces for reviewing accounts and individual jobs. Mobile layout collapses to a readable single-column queue.

**Signature elements:** Compensation-confidence badges, an explicit review-first safety chip, a source-health ledger, a job-detail scorecard that shows why a role matched, needs pay verification, or failed, plus a source-cited company-signal timeline and concise cold-call brief.

**Typography and voice:** Clear professional sans-serif hierarchy; concise financial-operator language such as “Verified compensation,” “Needs your review,” and “Ready to prepare,” not generic recruiting jargon.

## Project structure

```text
backend/        FastAPI API, SQLAlchemy models, source connectors, filters, scoring, Celery tasks
frontend/       React dashboard, API client, responsive styles
automation/     Playwright draft-fill helpers; no-submit guardrails
config/         Docker and application configuration templates
data/local/     Git-ignored local resume/profile seed and uploads
```

## Material constraints

The user will upload the master resume through the dashboard or place the supplied local seed file in `data/local/`. Live LLM tailoring requires an API key supplied through the local `.env`, but deterministic screening and the dashboard work without one. Public sources do not reliably expose exact hybrid site coordinates; unresolved hybrid distance is never silently treated as qualified.
