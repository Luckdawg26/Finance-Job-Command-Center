from __future__ import annotations

from app.config import Settings


def coverage_status(settings: Settings) -> dict:
    """Return only setup metadata; no third-party credentials or private mailbox data."""
    direct = [
        {
            "key": "greenhouse", "name": "Greenhouse", "lane": "Direct public ATS", "ready": True,
            "setup": "Paste an employer public careers URL or exact board token.",
            "detail": "Read-only public employer postings; never application endpoints.",
        },
        {
            "key": "lever", "name": "Lever", "lane": "Direct public ATS", "ready": True,
            "setup": "Paste an employer public careers URL or exact site slug.",
            "detail": "Read-only public employer postings; dates are tracked first-seen/last-seen when absent.",
        },
        {
            "key": "ashby", "name": "Ashby", "lane": "Direct public ATS", "ready": True,
            "setup": "Paste an employer public careers URL or exact board name.",
            "detail": "Read-only public employer postings with compensation where the employer exposes it.",
        },
        {
            "key": "smartrecruiters", "name": "SmartRecruiters", "lane": "Direct public ATS", "ready": True,
            "setup": "Add an approved public company identifier or its public SmartRecruiters careers URL.",
            "detail": "Read-only public postings for that named company; no internal-posting or application access.",
        },
        {
            "key": "adzuna", "name": "Adzuna", "lane": "Broad-market API", "ready": settings.adzuna_ready,
            "setup": "Add ADZUNA_APP_ID and ADZUNA_APP_KEY to local .env, then restart.",
            "detail": "Credentialed aggregator results remain leads until the direct employer posting verifies terms.",
        },
    ]
    alerts = [
        {"name": "LinkedIn Jobs", "setup_url": "https://www.linkedin.com/help/linkedin/answer/a511279", "detail": "Create targeted email alerts; send only alerts to the JobAlerts label."},
        {"name": "Indeed", "setup_url": "https://www.indeed.com/career-advice/finding-a-job/how-indeed-job-alerts-help-job-seekers", "detail": "Create saved-search alerts; use Gmail label intake rather than candidate-side scraping."},
        {"name": "Monster", "setup_url": "https://www.monster.com/", "detail": "Create CFO, interim, fractional, VP Finance, and consulting alerts; route emails to JobAlerts."},
        {"name": "Robert Half", "setup_url": "https://www.roberthalf.com/us/en/find-jobs/job-alerts", "detail": "Create separate interim CFO, contract, executive, and finance leadership alerts."},
        {"name": "ZipRecruiter", "setup_url": "https://support.ziprecruiter.com/candidate/s/article/What-are-Job-Alerts", "detail": "Enable daily alerts in the candidate account and route them to JobAlerts."},
        {"name": "CareerBuilder", "setup_url": "https://www.careerbuilder.com/", "detail": "Use authenticated saved-search alerts and route the emails to JobAlerts."},
        {"name": "The Ladders", "setup_url": "https://support.theladders.com/en_us/what-is-premium-membership-H1mlLyYgll", "detail": "Optional licensed senior-role alerts; never use application-submission services."},
        {"name": "Tatum", "setup_url": "https://www.tatum-us.com/careers/jobs/", "detail": "Subscribe to executive/interim finance alerts and route them to JobAlerts."},
        {"name": "FEI Career Center", "setup_url": "https://jobs.financialexecutives.org/", "detail": "Create finance-executive alerts for CFO, treasury, controller, SEC, and public-company work."},
    ]
    manual = [
        {"name": "Korn Ferry Interim Network", "detail": "Candidate profile and manual relationship import."},
        {"name": "Catalant / GLG / BoardProspects", "detail": "Use permitted member notifications or manual project imports only."},
        {"name": "Executive finance search firms", "detail": "Use permitted relationship referrals, newsletters, and manual opportunity imports only."},
    ]
    return {"direct": direct, "alerts": alerts, "manual": manual, "gmail_ready": settings.gmail_ready}
