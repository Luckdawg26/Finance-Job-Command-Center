# Opportunity Source Expansion — Verified Options

## Recommendation

The command center should use a layered intake model rather than depend on a small number of direct employer boards:

1. **Direct public ATS feeds** for high-quality, structured, employer-originated postings.
2. **A licensed job-search aggregator** to broaden coverage beyond the selected target-company watchlist.
3. **A Gmail job-alert label** to centralize alerts from platforms and executive recruiters that should not be scraped.
4. **Manual/CSV intake** for referrals and one-off listings.

Every source remains subject to the existing title, US-location, fresh-date, and verified-pay rules. A source-provided salary is parsed, but an aggregator’s estimate is not treated as verified pay until the primary employer listing supports it.

## Ashby — priority direct connector

Ashby publishes a documented job-board endpoint that can return all current public postings for a named employer job board. Its data can include the job title, location, workplace type, plain description, `publishedAt`, hosted job URL, application URL, and—when requested—compensation tiers and salary summaries. This aligns directly with the command center’s freshness and pay-validation gates. It needs an employer’s public Ashby job-board name, not an API key.

**Implementation:** Add an `ashby` source type and a curated Ashby company watchlist. The source catalog should manage the board names, deduplicate hosted/apply URLs against other feeds, and record source health.

## Adzuna — priority broad-market connector

Adzuna provides a developer API for current job ads, keyword/location search, job details, and salary-related data. It requires a user-owned API key. It is suited to broad discovery, not automatic qualification: results should be deduplicated to primary employer URLs where possible and treated as leads until their pay, employer, and posting date are verified.

**Implementation:** Add an optional `adzuna` connector driven by a locally stored app ID/key. Use CFO, interim CFO, fractional CFO, controller, SEC reporting, capital-markets, and finance-consulting queries with remote/Georgia location scopes. Place salary-unknown or indirect aggregator results in a clearly labeled lead/potential workflow rather than the verified review queue.

## Gmail label intake — immediate coverage without scraping

The existing Gmail connector can consolidate alert emails that Mark deliberately labels `JobAlerts`. Create Gmail filters for LinkedIn Jobs, Indeed, ZipRecruiter, Built In, CFO/finance newsletters, retained executive-search firms, private-equity portfolio alerts, and selected target-company career alerts. This avoids scraping those services and preserves a human-controlled intake boundary. Gmail alerts are stored as discovered leads, not automatically qualified jobs.

## SmartRecruiters — target-company only

SmartRecruiters documents a Posting API, but its public posting access requires an API key or OAuth client credentials. It is not an anonymous universal source. Add it only when a target employer offers the needed access or the company provides a usable approved feed.

## Source types not recommended for automated scraping

Do not scrape LinkedIn, Indeed, recruiter portals, or applicant-tracking sites that do not expose an approved public feed/API. These channels can still be centralized through Gmail alerts, direct employer links, or manual/CSV imports.

## References

[1]: https://developers.ashbyhq.com/docs/public-job-posting-api "Ashby Job Postings API"
[2]: https://developer.adzuna.com/ "Adzuna API"
[3]: https://developers.smartrecruiters.com/docs/posting-api "SmartRecruiters Posting API"
