# Public job source connector notes

Greenhouse public job boards use the board token from an employer’s public careers URL. The application queries `GET https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true` for published jobs, then requests an individual job with `?pay_transparency=true` when compensation detail is needed. The connector preserves the job-post `id`, `title`, `location.name`, HTML `content`, `updated_at`, `absolute_url`, and published pay ranges. It uses conservative polling and backoff because the public documentation does not specify an unlimited GET quota.

Lever public postings use a company-specific site token from `jobs.lever.co/{site}`. The application queries the documented backend-only endpoint `GET https://api.lever.co/v0/postings/{site}?mode=json&skip=0&limit=50`, handling pagination. It retains the public `id`, `text`, `categories.location`, `categories.allLocations`, `country`, `workplaceType`, `descriptionPlain`, `salaryRange`, `salaryDescriptionPlain`, `hostedUrl`, and `applyUrl` fields. Lever does not document an updated timestamp for public postings, so the application records observation time and hashes canonical content instead of inventing a source-update date. The browser never calls Lever directly because its public API is CORS-restricted to the employer’s own domains.

The product does not enumerate boards, scrape LinkedIn or Indeed, automate applications, or call vendor application-creation endpoints. It accepts verified user-supplied board tokens/sites, retrieves public published postings from backend workers, and directs applicants to a hosted application page.

## References

[1]: https://docs.greenhouse.io/job-board.html "Greenhouse Job Board API"
[2]: https://github.com/lever/postings-api "Lever Postings API"
[3]: https://github.com/lever/postings-api#post-application-rate-limit "Lever Postings application rate limits"
[4]: https://hire.lever.co/developer/documentation "Lever Data API documentation"
