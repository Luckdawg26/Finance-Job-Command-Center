# Finance Opportunity & Outreach Command Center

The app should become more than a job board tracker. Its job should be to surface companies with a real finance need, explain **why now**, identify the right person to approach, and make every call or email more informed and less burdensome. The final submission of an employment application or a public-facing outreach message should remain yours, but the research, prioritization, drafting, and follow-up management can be centralized.

## Build an account radar, not only a job queue

Add an **Accounts** workspace alongside the current job pipeline. An account is a company that could need fractional CFO, interim CFO, transaction-readiness, SEC reporting, cash-management, or finance-transformation help—even if it has no open job posting.

Each account should have a fit profile: industry, ownership, public/private status, employee band, estimated revenue band if licensed data supports it, location, target service, known finance leader, and a short reason it belongs on the list. The app should score the account separately from a job listing. A strong target is not merely a company with a CFO title posted; it is a company where Mark’s experience matches a timely business situation.

Use a simple, transparent score rather than a black-box score:

- **40 points — service fit:** public-company reporting, capital raise, transaction, restructuring, acquisition integration, rapid growth, complex close, or finance-leadership gap.
- **25 points — live trigger:** a recent event that creates a reason to start a conversation.
- **20 points — decision-maker reachability:** an identified CEO, founder, owner, board/audit leader, operating partner, or hiring executive with a lawful, licensed contact path.
- **15 points — practical fit:** geography, company size, engagement type, and a reasonable ability to pay for advisory work.

The dashboard should then show **Call this week**, **Research next**, **Nurture**, **Active conversation**, **Proposal**, and **Do not pursue**—separate from the employment-application pipeline.

## Add timely company signals

The most valuable improvement is a **Company Signal Engine**. It should monitor public, permitted information and create a short, sourced brief rather than a generic lead.

For public companies, the SEC’s data APIs provide real-time filing history and XBRL financial-statement data without an API key. The app can watch recent 8-K, 10-Q, 10-K, S-1, and related filing activity and flag specific, reviewable events such as a newly announced financing, acquisition, leadership change, auditor change, late filing, or a disclosed financial-reporting issue. The system should label the filing and link to it; it should never infer distress or make accusatory outreach claims. [1]

For private companies, add an optional licensed company-data lane for financing, investor, employee-growth, ownership, and portfolio-company signals. This should be a connector to a user-selected provider or a CSV import, not a scraper. The resulting account card should state the source and date of every signal.

Useful alert categories include:

- Finance-leadership hiring: CFO, VP Finance, Controller, SEC Reporting, FP&A, M&A integration, and treasury roles.
- Transaction and capital signals: announced acquisition, capital raise, refinancing, new sponsor ownership, IPO/S-1 activity, or a major strategic partnership.
- Reporting and execution signals: rapid growth, expansion, repeated finance openings, financial-system transition, or a board/audit-committee need.
- Relationship signals: a referral, a recruiter alert, a former colleague, a portfolio-company connection, or a relevant event/newsletter mention.

## Broaden job discovery responsibly

The app should add source types in layers, with the exact source and date retained on every record.

**First, add Ashby.** Ashby has a documented public job-posting API that exposes published date, workplace type, job description, hosted and application URLs, and optional compensation data. That makes it a strong direct-employer source for the current freshness and verified-pay rules. [2]

**Second, add an optional Adzuna connector.** Adzuna’s job-search API is useful for broad-market discovery and current job ads, but it requires a user-owned API key. Treat those results as leads until the primary employer posting confirms title, date, and compensation. [3]

**Third, fully use Gmail label intake.** Route selected alerts from LinkedIn Jobs, Indeed, ZipRecruiter, executive-search firms, CFO/fractional-CFO newsletters, private-equity portfolio alerts, and target companies into the app’s dedicated `JobAlerts` label. This creates broad coverage without scraping sites that do not expose approved feeds.

**Fourth, use SmartRecruiters selectively.** SmartRecruiters offers a Posting API, but its documented access requires an API key or OAuth client credentials. It is appropriate for a named target company with approved access, not a broad anonymous feed. [4]

Also add de-duplication across all connectors. If an Adzuna alert, Gmail notice, and direct ATS source point to the same company/job URL, the app should merge them into one opportunity and preserve all observed sources.

## Make cold-call outreach practical

The account workspace should create a **call brief**, not a mass-email sequence. Before you contact a company, the app should assemble one screen with:

- Company snapshot and service-fit score.
- Two or three dated, cited signals.
- Recommended contact role and any lawfully obtained contact details.
- A 30-second call opener tailored to the signal.
- Three discovery questions.
- Likely objection and a concise response.
- A manually approved follow-up email draft.
- Call outcome, notes, next step, and next-touch date.

For example, the system might recommend: “CFO/Controller opening plus recent acquisition announcement; lead with close, reporting, and integration readiness.” It should not claim the company has a problem the public evidence does not support.

Add an **Outreach Queue** with daily limits: for example, 10 researched calls, 5 thoughtful follow-ups, and 3 relationship/referral requests. This is more effective than volume because it maintains quality and lets you measure the funnel: accounts researched, calls completed, conversations, qualified advisory opportunities, proposals, and wins.

## Keep data acquisition lawful and useful

Do not scrape LinkedIn, Indeed, job boards, or personal data behind login walls. Do not send automated cold emails or LinkedIn messages from the app. Use official APIs, company public feeds, user-authorized Gmail alerts, licensed data providers, and manual imports. Any contact-data provider should be selected deliberately, with its license, allowed use, opt-out requirements, and data source shown in the account record.

## Recommended build order

1. **Ashby + job deduplication:** gives the quickest quality gain in direct employer opportunities.
2. **Account radar + call queue:** turns promising companies into organized outreach work rather than disconnected job records.
3. **SEC public-company signal monitor:** gives you credible, date-stamped reasons to contact public-company prospects. It is especially aligned with your public-company CFO background.
4. **Gmail alert activation and taxonomy:** expands coverage immediately through sources you choose.
5. **Optional Adzuna connector:** adds broader market coverage after you create its API credentials.
6. **Licensed company/contact enrichment:** only after choosing a provider and its permitted use case.

The highest-value next release is therefore **Account Radar + Call Queue + Ashby + SEC Signal Watch**. That directly supports both consulting client acquisition and appropriate executive/interim opportunities, while preserving the app’s review-first operating model.

## References

[1]: https://www.sec.gov/search-filings/edgar-application-programming-interfaces "SEC EDGAR Application Programming Interfaces"
[2]: https://developers.ashbyhq.com/docs/public-job-posting-api "Ashby Job Postings API"
[3]: https://developer.adzuna.com/ "Adzuna API"
[4]: https://developers.smartrecruiters.com/docs/posting-api "SmartRecruiters Posting API"
