# Finance Job Command Center

A self-hosted, review-first dashboard for sourcing and preparing high-compensation US Finance and Accounting opportunities for Mark Lucky. It is designed for Fractional CFO, interim CFO, senior finance, SEC reporting, capital markets, restructuring, M&A, Controller, FP&A, and senior accounting-advisory work.

The command center discovers jobs from a curated public employer-board catalog, public Greenhouse, Lever, and Ashby boards, an optional Adzuna search, a user-selected Gmail job-alert label, and manual/CSV imports. It also includes an **Account Radar** for target-company research, source-cited public SEC filing signals, and a review-controlled call queue. It separates verified-pay opportunities from high-fit roles whose compensation needs confirmation, scores against Mark’s profile, drafts tailored materials for qualified roles, and assembles a review packet. It never sends an email, places a call, posts a message, submits an external application, bypasses a CAPTCHA, uses stealth, or automates the final Submit action.

## Start on Windows Docker Desktop

1. Install and start [Docker Desktop for Windows](https://www.docker.com/products/docker-desktop/).
2. Copy `.env.example` to `.env` in the project root and set a strong local `POSTGRES_PASSWORD`. Add `OPENAI_API_KEY` only if you want optional LLM-powered tailoring; the application still screens and creates template materials without it.
3. From PowerShell or Windows Terminal in this folder, run:

   ```powershell
   .\start-windows.ps1
   ```

   The launcher creates `.env` from the template when needed, pauses for you to choose a strong local PostgreSQL password, builds the local API and dashboard images with ordinary `docker build` commands, and then starts the stack with `docker compose up --no-build`. This intentionally bypasses the Docker Desktop Bake build path. After installing an update, use `.\start-windows.ps1 -Fresh` from PowerShell to remove old local images and rebuild without Docker cache.

4. Open `http://localhost:8080` in a browser. The dashboard is bound to `127.0.0.1`, so it is available only from this Windows computer—not other devices on the home or office network. The API health endpoint is `http://localhost:8000/api/health` inside the Compose network; the frontend proxies API requests through the same local origin.

The local database is stored in the Docker volume `postgres_data`. Candidate uploads and the local profile seed stay in `data/local/`, which is intentionally ignored by Git.

## First-use workflow

Open **Candidate profile** and confirm work authorization, notice period, LinkedIn URL, and all standard answers. The supplied local seed reflects the attached resume, but profile data should be reviewed before it is used in an application packet.

Start with **Install starter catalog**. It creates or repairs the verified public-source set automatically, so you do not need to locate a board token or Lever site slug. Click **Run discovery**. The application retrieves published positions from backend-only public APIs, so browser CORS and source-site UI changes do not affect the dashboard.

You can still add a specific company manually. The board identifier is the short exact value in that public URL, not a descriptive label. For example, `boards.greenhouse.io/armada` uses the token `armada`, and `jobs.lever.co/crowdhealth` uses the site slug `crowdhealth`. A manual **Run discovery** completes immediately, refreshes the source rows, and reports how many published roles were fetched. The **Screening evidence** section then shows why any fetched roles were excluded from the review queue.

Jobs with explicit verified compensation of at least `$100/hour` or `$208,000 annual base` are eligible for the verified review queue. Salary is never inferred. A fresh, US-eligible, high-fit target role with missing or ambiguous pay appears in **Pay to verify** instead; it is not qualified, cannot be prepared for submission, and needs a human confirmation of terms first. The source must expose a posting timestamp no more than 72 hours old; a source that does not disclose a date is shown in the screening evidence rather than treated as fresh. Hybrid roles near Atlanta/Georgia are marked for commute confirmation rather than silently treated as inside the 70-mile radius.

To batch-screen roles you already found, use [config/manual-job-import-template.csv](config/manual-job-import-template.csv) in the **Add a job** workflow. Its required columns are `title`, `company`, `apply_url`, and `description_text`; the salary text should reproduce the listing’s explicit rate or base range.

Greenhouse, Lever, Ashby, and SmartRecruiters are direct public-board source types. The other supported input paths are **Gmail job-alert intake**, **Add a job**, CSV import for a public listing you found through another source, and optional Adzuna broad-market search once its local API keys are configured. The same title, location, and freshness gates apply to every manual or CSV import; salary-unknown roles may appear only in the clearly marked Pay to verify lane. Aggregator results are treated as leads until the employer’s primary posting confirms the key terms.

### Source Coverage Center

Open **Sources → Source coverage** for the active private-sector intake map. It shows which direct connectors are ready, how to add each public employer board, and the correct alert workflow for LinkedIn, Indeed, Monster, Robert Half, ZipRecruiter, CareerBuilder, The Ladders, Tatum, and FEI Career Center. For these alert-only platforms, create the platform's own alert and route only those emails to the Gmail `JobAlerts` label; the dashboard does not scrape, log in to, or submit through those sites.

For a SmartRecruiters employer board, select **Add SmartRecruiters** inside the Coverage Center and paste the public company board URL such as `https://jobs.smartrecruiters.com/company-name`. The source form derives the company identifier and only reads public job listings for that employer. Government job and procurement sources are intentionally excluded from the application.

### Account Radar and Call Queue

Use **Account Radar → Add account** to create a local target-company record. Give it a transparent score across service fit, live trigger, reachability, and practical fit; record a next action; then move it to **Call this week** only when you are ready to make a thoughtful outreach attempt. You may add contacts that you have a lawful reason to use, source-linked manual signals, and a record of calls, research, meetings, or emails you personally sent.

Open an account to build a **Call brief**. It presents a starter opener, discovery questions, an objection frame, and a follow-up draft for review. It is not a sending system. You must verify every public signal, personalize every statement, and personally decide whether to call or send anything.

### Optional SEC Watch

For an account with a public-company ticker or CIK, the dashboard can monitor public SEC filing metadata. In `.env`, set an identifying SEC-compliant user agent and enable the watch:

```dotenv
SEC_USER_AGENT=Your Name your-email@example.com
SEC_WATCH_ENABLED=true
SEC_SIGNAL_LOOKBACK_DAYS=90
```

Restart with `.\start-windows.ps1`, then use **Sync SEC Watch** or **Sync SEC filings** from the account. The app saves filing dates and links to the underlying public filing. It labels only the relevant form/item metadata as a potential signal; it does not assert a business problem or send an outreach message.

### Small-to-mid-size SEC trigger discovery

**Run SEC trigger scan** searches the configured public-filing triggers and date windows, then processes all selected candidate companies by default. Small-to-mid-size targeting uses filer-status proxies and documented exclusions, not a market-cap or revenue cutoff. See [SEC-TRIGGER-LEADS.md](SEC-TRIGGER-LEADS.md) for the trigger definitions and scope.

Scans run in the existing Celery worker with durable PostgreSQL progress. The dashboard recovers an active scan after browser refresh, and duplicate starts join that scan rather than creating competing work. **Latest SEC check** and **Filings checked (latest run)** describe the same latest attempt; older successful history is shown separately. **Reload saved data** reloads saved records and job status only; it does not start a new external scan.

The scanner uses stable filing-date/document-ID ordering, reads all pages through the reported totals, and reconciles distinct rows. Safety limits, an upstream failure, or incomplete query coverage remain visible as partial/error rather than a false success. Completion means the configured searches and candidate processing finished, not that every possible market filing was examined. The December 3, 2026 deployed live verification completed all configured queries and 836/836 candidates without reported errors; that run took about seven minutes. Future durations depend on SEC availability and volume.

### Optional Adzuna broad-market search

Create a developer account with Adzuna, then place the credentials only in local `.env`:

```dotenv
ADZUNA_APP_ID=your-app-id
ADZUNA_APP_KEY=your-app-key
```

Restart the stack. In **Add source**, choose **Adzuna search** and enter a query such as `Fractional CFO` or `Interim CFO`. The app will show any provider error in Source health; never paste API keys into the dashboard form.

### Optional Gmail job-alert intake

Create a Gmail label named `JobAlerts`, then use Gmail filters to route only the job-alert emails you want reviewed into that label. Run:

```powershell
.\connect-gmail-alerts.ps1
```

The script asks for your Gmail address, label, and a Google app password without echoing it. Then restart the app with `.\start-windows.ps1` and use **Gmail alerts → Sync Gmail now**. This connection is read-only and label-only: the app cannot read the rest of the mailbox, send email, or submit an application. It stores the alert sender, subject, timestamp, and an available job link—not the full email body—and presents the item as a **Discovered** lead for source-page verification. Google requires 2-Step Verification to create an app password, and app passwords may be unavailable on managed/Advanced Protection accounts. See [Google's app-password guidance](https://support.google.com/mail/answer/185833?hl=en).

For a qualified job, open the review panel and click **Prepare**. The system creates a cover letter, tailored bullet plan, standard-answer draft, and downloadable packet. Review and edit these materials. Then open the hosted application URL, complete the final ATS form in your own browser, and only afterward click **Mark manually applied** in the dashboard.

## Optional LLM tailoring

Set these values in `.env`:

```dotenv
OPENAI_API_KEY=your-key
OPENAI_MODEL=gpt-4.1-mini
```

The LLM is used only to draft matching and writing material after hard filters run. It does not select jobs, override compensation or location gates, or submit applications. If no API key is configured, the product creates deterministic, profile-aware template materials instead.

## Scheduling and sources

The Compose stack includes a Celery worker and beat scheduler. Scheduled discovery and SEC Watch are disabled by default. After you have reviewed active sources and watched accounts, set `SCHEDULED_DISCOVERY_ENABLED=true` in `.env` and restart the stack. `DISCOVERY_INTERVAL_HOURS=4` controls both the public-source refresh and the SEC account-watch cadence; SEC watch runs only when `SEC_WATCH_ENABLED=true` and an identifying `SEC_USER_AGENT` is present.

The product intentionally supports public Greenhouse, Lever, Ashby, and SmartRecruiters boards; optional Adzuna discovery; SEC filing metadata for user-selected private-sector Account Radar targets; Gmail label intake; and manual/CSV imports. It does not scrape LinkedIn or Indeed, enumerate logged-in services, infer private contact information, call ATS application-submission APIs, or include government job or procurement sources.

## Guarded Playwright helper

`automation/ats_draft_fill.py` is an isolated local helper for basic, standard fields on supported Greenhouse/Lever-style pages. It fills only routine fields, captures a screenshot, and stops. It never clicks Submit, never attempts stealth, and stops on a CAPTCHA or unsupported workflow. The ordinary dashboard path—review packet plus direct hosted application link—is more reliable.

## Developer checks

```bash
# Backend tests (from backend/)
python -m pytest tests -q

# Frontend build (from frontend/)
npm install
npm run build

# Frontend refresh regressions (from project root; Node.js with TypeScript support)
node --test frontend/tests/refresh-errors.test.mjs

# Compose syntax (from project root)
docker compose config
```

The December 3, 2026 deployment passed 118 backend and 24 frontend tests, plus the production build and a live SEC scan. This repository contains source, tests, and setup templates only. Live `.env` files, database backups, candidate profiles/uploads, scan-result exports, and Docker Desktop's credential-bearing generated `bridge/` manifests are intentionally excluded. Keep those files local and back up the database separately; GitHub is not a backup of the running application's private data.

## Public-source notes

See [config/source-connector-research.md](config/source-connector-research.md) for the documented public interfaces and field mapping. The app uses official backend GET endpoints, preserves source IDs and observation times, and keeps audit records of every qualification decision.

## Important operating boundary

This application is a decision-support and draft-preparation system. You remain responsible for verifying job terms, reviewing tailored materials, handling any disclosure questions, and explicitly submitting each external application.
