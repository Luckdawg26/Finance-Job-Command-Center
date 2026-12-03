"""Curated, source-linked Account Radar starter records for Lucky CFO Advisory.

The catalog supplies research leads only. It makes no assertion that a company needs
CFO advisory services and deliberately avoids personal contact information.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Account, AccountSignal


CATALOG_VERSION = "2026-11-01"

# Fields come from an independently verified public-source research pass.
# Scores are transparent preliminary prioritization inputs, not predictions of buying intent.
ACCOUNT_TARGETS = (
    {
        "name": "Bakkt, Inc.", "website_url": "https://bakkt.com/", "ticker": "BKKT", "cik": "0001820302",
        "industry": "Financial technology and digital-asset infrastructure", "ownership": "public", "headquarters": "Atlanta, Georgia",
        "target_service": "Public-company finance, reporting, planning, and transaction-readiness research",
        "outreach_stage": "research", "service_fit_score": 19, "trigger_score": 8, "reachability_score": 10, "practical_fit_score": 12,
        "next_action": "Review current public filings and confirm whether the defined advisory scope fits before considering any outreach.",
        "factual_context": "Bakkt reported six commercial offerings live across Bakkt Markets and $168.8 million in Q2 2026 total transacting volume in its August 10, 2026 results release.",
        "context_url": "https://investors.bakkt.com/news-releases/news-release-details/bakkt-reports-second-quarter-2026-results",
        "notes": "Research lead only. Public sources describe current reporting and commercial context; they do not establish a finance problem or a need for consulting. Sources: https://www.sec.gov/Archives/edgar/data/1820302/000162828026055275/bakkt-20260630.htm | https://investors.bakkt.com/",
    },
    {
        "name": "Cardlytics, Inc.", "website_url": "https://www.cardlytics.com/", "ticker": "CDLX", "cik": "0001666071",
        "industry": "Commerce media and financial technology", "ownership": "public", "headquarters": "Atlanta, Georgia",
        "target_service": "Strategic finance, planning, and reporting research", "outreach_stage": "research",
        "service_fit_score": 17, "trigger_score": 4, "reachability_score": 10, "practical_fit_score": 10,
        "next_action": "Review public filings and company materials; do not infer a need from the scheduled results announcement.",
        "factual_context": "On October 22, 2026, Cardlytics announced it would report third-quarter 2026 financial results on November 5, 2026.",
        "context_url": "https://ir.cardlytics.com/news/news-details/2026/Cardlytics-to-Report-Third-Quarter-2026-Results-on-November-5/default.aspx",
        "notes": "Research lead only. The dated earnings-calendar item is public context, not evidence of a consulting need. Sources: https://ir.cardlytics.com/overview/default.aspx | https://www.sec.gov/edgar/browse/?CIK=0001666071",
    },
    {
        "name": "REPAY Holdings Corporation", "website_url": "https://repay.com/", "ticker": "RPAY", "cik": "0001720592",
        "industry": "Payment technology and integrated payment processing", "ownership": "public", "headquarters": "Atlanta, Georgia",
        "target_service": "Strategic finance and public-company reporting research", "outreach_stage": "research",
        "service_fit_score": 18, "trigger_score": 7, "reachability_score": 10, "practical_fit_score": 10,
        "next_action": "Review the latest public filings and verify service alignment before any outreach decision.",
        "factual_context": "On March 9, 2026, REPAY announced fourth-quarter and full-year 2025 results and provided a 2026 outlook.",
        "context_url": "https://investors.repay.com/news-releases/news-release-details/repay-reports-fourth-quarter-and-full-year-2025-financial",
        "notes": "Research lead only. Results reporting is not evidence of a finance problem or advisory demand. Sources: https://www.sec.gov/Archives/edgar/data/1720592/000095017025030855/rpay-20241231.htm | https://investors.repay.com/",
    },
    {
        "name": "Atlanticus Holdings Corporation", "website_url": "https://www.atlanticus.com/", "ticker": "ATLC", "cik": "0001464343",
        "industry": "Financial technology and consumer finance", "ownership": "public", "headquarters": "Atlanta, Georgia",
        "target_service": "Public-company finance, planning, reporting, and transaction-advisory research", "outreach_stage": "research",
        "service_fit_score": 24, "trigger_score": 5, "reachability_score": 11, "practical_fit_score": 9,
        "next_action": "Review current public filings and investor materials to determine whether an evidence-based advisory topic exists.",
        "factual_context": "Atlanticus reported in its FY2025 Form 10-K that it closed the Mercury acquisition on September 11, 2025, for approximately $166.5 million in cash.",
        "context_url": "https://www.sec.gov/Archives/edgar/data/1464343/000143774926007972/atlc20251231_10k.htm",
        "notes": "Research lead only. A completed acquisition is a dated public fact, not a current outreach trigger or evidence of need. Sources: https://investors.atlanticus.com/overview/default.aspx | https://data.sec.gov/submissions/CIK0001464343.json",
    },
    {
        "name": "BlueLinx Holdings Inc.", "website_url": "https://bluelinxco.com/", "ticker": "BXC", "cik": "0001301787",
        "industry": "Building-products wholesale distribution", "ownership": "public", "headquarters": "Marietta, Georgia",
        "target_service": "Financial planning, reporting, and finance-function support research", "outreach_stage": "research",
        "service_fit_score": 24, "trigger_score": 2, "reachability_score": 12, "practical_fit_score": 8,
        "next_action": "Keep in research and review public filings before considering outreach.",
        "factual_context": "BlueLinx's Form 10-Q for the quarter ended July 4, 2026 states that it operates as a two-step distributor with one reportable segment for financial reporting.",
        "context_url": "https://www.sec.gov/Archives/edgar/data/1301787/000162828026052605/bxc-20260704.htm",
        "notes": "Research lead only. The filing supports company-profile research and does not establish an advisory need. Sources: https://investors.bluelinxco.com/overview/default.aspx",
    },
    {
        "name": "Cumulus Media Inc.", "website_url": "https://www.cumulusmedia.com/", "ticker": "", "cik": "",
        "industry": "Audio-first media and radio broadcasting", "ownership": "private", "headquarters": "Atlanta, Georgia",
        "target_service": "Financial planning, reporting, and capital-structure research", "outreach_stage": "research",
        "service_fit_score": 19, "trigger_score": 18, "reachability_score": 11, "practical_fit_score": 6,
        "next_action": "Verify current post-emergence priorities and service fit from public sources; defer any outreach decision to human review.",
        "factual_context": "On October 16, 2026, Cumulus Media reported emerging from Chapter 11 and issuing new unlisted equity primarily to holders of secured claims.",
        "context_url": "https://www.sec.gov/Archives/edgar/data/0001058623/000110465926116470/tm2625433d5_8k.htm",
        "notes": "Sensitive research lead only. This restructuring context does not establish need and should be reviewed carefully before any contact. Sources: https://www.cumulusmedia.com/about-us/contact-us/",
    },
    {
        "name": "KORE Group Holdings, Inc.", "website_url": "https://www.korewireless.com/", "ticker": "", "cik": "",
        "industry": "IoT connectivity, device solutions, and managed services", "ownership": "private", "headquarters": "Atlanta, Georgia",
        "target_service": "Financial planning, reporting, and finance-operations research", "outreach_stage": "research",
        "service_fit_score": 10, "trigger_score": 5, "reachability_score": 6, "practical_fit_score": 8,
        "next_action": "Verify ownership and portfolio-company fit before considering any outreach.",
        "factual_context": "SEC reporting states KORE completed its July 21, 2026 merger and became a wholly owned subsidiary of an affiliate of KONA Parent L.P.",
        "context_url": "https://www.sec.gov/Archives/edgar/data/0001855457/000114036126029039/ef20078282_8k.htm",
        "notes": "Research lead only. The completed merger is dated public context, not evidence of a finance problem or advisory need. Sources: https://www.korewireless.com/contact-us/",
    },
    {
        "name": "CoreCard Corporation", "website_url": "https://corecard.com/", "ticker": "", "cik": "",
        "industry": "Financial-technology software and payment processing", "ownership": "subsidiary", "headquarters": "Norcross, Georgia",
        "target_service": "General CFO-advisory research; company-specific fit remains unvalidated", "outreach_stage": "research",
        "service_fit_score": 12, "trigger_score": 8, "reachability_score": 7, "practical_fit_score": 5,
        "next_action": "Confirm whether subsidiaries of public companies are in scope and identify the appropriate corporate review path.",
        "factual_context": "CoreCard's SEC Form 8-K reports that its merger with Euronet closed on October 30, 2025 and CoreCard became a wholly owned Euronet subsidiary.",
        "context_url": "https://www.sec.gov/ix?doc=/Archives/edgar/data/320340/000143774925032421/ins20251029_8k.htm",
        "notes": "Research lead only. The historical registrant CIK is deliberately not loaded for SEC Watch because CoreCard is no longer independently public. Sources: https://corecard.com/",
    },
    {
        "name": "AvidXchange Holdings, Inc.", "website_url": "https://www.avidxchange.com/", "ticker": "", "cik": "",
        "industry": "Accounts-payable automation software and payments", "ownership": "private", "headquarters": "Charlotte, North Carolina",
        "target_service": "General CFO-advisory research; specific service fit unvalidated", "outreach_stage": "research",
        "service_fit_score": 18, "trigger_score": 3, "reachability_score": 9, "practical_fit_score": 7,
        "next_action": "Verify the current private-company structure and relevant public business route before considering outreach.",
        "factual_context": "On October 15, 2025, AvidXchange announced that TPG and Corpay completed their acquisition, making AvidXchange a private company valued at approximately $2.2 billion.",
        "context_url": "https://www.avidxchange.com/press-releases/tpg-corpay-complete-acquisition-of-avidxchange/",
        "notes": "Research lead only. The former public-company CIK is not loaded for SEC Watch because the issuer is private. Sources: https://www.avidxchange.com/about/",
    },
    {
        "name": "nCino, Inc.", "website_url": "https://www.ncino.com/", "ticker": "NCNO", "cik": "0001902733",
        "industry": "Cloud banking and financial-institution software", "ownership": "public", "headquarters": "Wilmington, North Carolina",
        "target_service": "Public-company finance and strategic-finance advisory research", "outreach_stage": "research",
        "service_fit_score": 16, "trigger_score": 5, "reachability_score": 10, "practical_fit_score": 9,
        "next_action": "Review the latest SEC filing and company materials before any outreach decision.",
        "factual_context": "In its Form 10-Q for the quarter ended July 31, 2026, nCino described itself as a cloud banking company providing software solutions to financial institutions.",
        "context_url": "https://www.sec.gov/ix?doc=/Archives/edgar/data/0001902733/000190273326000101/ncno-20260731.htm",
        "notes": "Research lead only. Public-company reporting is context, not proof of a consulting need. Sources: https://www.ncino.com/our-company | https://www.sec.gov/edgar/browse/?CIK=0001902733",
    },
    {
        "name": "OneTrust", "website_url": "https://www.onetrust.com/", "ticker": "", "cik": "",
        "industry": "Enterprise privacy, risk, and AI-governance software", "ownership": "private", "headquarters": "Atlanta, Georgia",
        "target_service": "Financial planning, forecasting, and strategic-finance research", "outreach_stage": "research",
        "service_fit_score": 25, "trigger_score": 10, "reachability_score": 8, "practical_fit_score": 10,
        "next_action": "Confirm current company fit and public evidence before deciding whether outreach is appropriate.",
        "factual_context": "On September 29, 2025, OneTrust announced a new global Atlanta headquarters with more than 400 local team members in 74,000 square feet of space.",
        "context_url": "https://www.prnewswire.com/news-releases/onetrust-accelerates-momentum-and-drives-leadership-in-ai-ready-governance-302569606.html",
        "notes": "Research lead only. OneTrust is privately held; a historical Form D identifier is not a public-company SEC Watch candidate. Sources: https://www.onetrust.com/about-us/ | https://www.onetrust.com/forms/contact-us/",
    },
    {
        "name": "Calendly", "website_url": "https://calendly.com/", "ticker": "", "cik": "",
        "industry": "Scheduling automation and meeting-workflow SaaS", "ownership": "private", "headquarters": "Atlanta, Georgia",
        "target_service": "Strategic finance, planning and analysis, and finance-operations research", "outreach_stage": "research",
        "service_fit_score": 20, "trigger_score": 8, "reachability_score": 6, "practical_fit_score": 11,
        "next_action": "Validate service and geographic fit from public information before considering any outreach.",
        "factual_context": "On August 19, 2026, Calendly announced Callie beta and Calendly Notetaker as part of an expanded AI product suite.",
        "context_url": "https://calendly.com/newsroom/press-release/calendly-new-ai-product-suite",
        "notes": "Research lead only. The product release is not evidence of a financial need. Sources: https://calendly.com/about",
    },
    {
        "name": "Stord", "website_url": "https://www.stord.com/", "ticker": "", "cik": "",
        "industry": "Supply-chain technology and logistics", "ownership": "private", "headquarters": "Atlanta, Georgia",
        "target_service": "CFO advisory and finance-leadership support research", "outreach_stage": "call_this_week",
        "service_fit_score": 25, "trigger_score": 19, "reachability_score": 12, "practical_fit_score": 11,
        "next_action": "Review the October 2026 credit-facility announcement and decide whether a company-level CFO-advisory outreach hypothesis is appropriate this week.",
        "factual_context": "On October 8, 2026, Stord announced a $400 million credit facility led by Citi.",
        "context_url": "https://www.stord.com/newsroom/stord-secures-400m-credit-facility-led-by-citi",
        "notes": "Reviewed call-queue hypothesis only. A financing announcement does not establish a finance problem or a need for a consultant. Use the public source, personalize carefully, and decide whether to contact through an appropriate company-level channel. Sources: https://www.stord.com/about | https://www.stord.com/newsroom/stord-raises-250m-series-f",
    },
    {
        "name": "Flock Safety", "website_url": "https://www.flocksafety.com/", "ticker": "", "cik": "",
        "industry": "Public-safety technology hardware and software", "ownership": "private", "headquarters": "Atlanta, Georgia",
        "target_service": "Planning, forecasting, reporting, and growth-finance research", "outreach_stage": "research",
        "service_fit_score": 20, "trigger_score": 5, "reachability_score": 8, "practical_fit_score": 9,
        "next_action": "Recheck current public company and financing signals before any outreach decision.",
        "factual_context": "Flock announced a $275 million fundraise led by Andreessen Horowitz on March 13, 2025.",
        "context_url": "https://www.flocksafety.com/blog/flock-safety-secures-major-funding",
        "notes": "Research lead only. The dated financing and facility information do not establish an advisory need. Sources: https://www.flocksafety.com/about | https://georgia.org/press-releases/2025/georgia-based-flock-safety-opens-new-97000-square-foot-manufacturing-facility",
    },
    {
        "name": "Fullstory", "website_url": "https://www.fullstory.com/", "ticker": "", "cik": "",
        "industry": "Digital-experience intelligence and behavioral analytics software", "ownership": "private", "headquarters": "Atlanta, Georgia",
        "target_service": "General CFO-advisory research", "outreach_stage": "research",
        "service_fit_score": 20, "trigger_score": 5, "reachability_score": 5, "practical_fit_score": 8,
        "next_action": "Continue public-source research and look for a verified finance-related signal before considering outreach.",
        "factual_context": "On October 6, 2026, Fullstory announced its 2026 Digital Benchmark Report, which analyzed more than 18.7 billion sessions across 2,600-plus organizations.",
        "context_url": "https://www.fullstory.com/fullstory-releases-2026-digital-experience-benchmark-report",
        "notes": "Research lead only. The benchmark release is company context, not evidence of financial need. Sources: https://www.fullstory.com/platform/",
    },
    {
        "name": "Salesloft", "website_url": "https://www.salesloft.com/", "ticker": "", "cik": "",
        "industry": "Sales engagement and revenue-orchestration software", "ownership": "private", "headquarters": "Atlanta, Georgia",
        "target_service": "Strategic finance and FP&A research for enterprise software", "outreach_stage": "research",
        "service_fit_score": 22, "trigger_score": 5, "reachability_score": 4, "practical_fit_score": 8,
        "next_action": "Verify the current combined-company scope, legal entity, and fit before considering outreach.",
        "factual_context": "On December 3, 2025, Salesloft announced it and Clari had completed their merger and named Steve Cox as CEO of the combined organization.",
        "context_url": "https://www.salesloft.com/company/newsroom/clari-salesloft-merger",
        "notes": "Research lead only. The merger is not a fresh trigger or evidence of a consulting need. Sources: https://www.vistaequitypartners.com/about/companies/salesloft/",
    },
    {
        "name": "Greenlight Financial Technology", "website_url": "https://greenlight.com/", "ticker": "", "cik": "",
        "industry": "Consumer and family financial technology", "ownership": "private", "headquarters": "Atlanta, Georgia",
        "target_service": "Financial planning, budgeting, forecasting, and growth-finance research", "outreach_stage": "research",
        "service_fit_score": 22, "trigger_score": 12, "reachability_score": 8, "practical_fit_score": 9,
        "next_action": "Validate service and geographic fit internally; use only an approved company-level public channel if retained as a target.",
        "factual_context": "Greenlight announced the launch of Greenlight Family Hub on June 25, 2026.",
        "context_url": "https://www.businesswire.com/news/home/20260625972230/en/Greenlight-Expands-Further-Into-Family-Tech-with-the-Launch-of-Greenlight-Family-Hub",
        "notes": "Research lead only. The product expansion is not evidence of a finance problem or demand for advisory services. Sources: https://greenlight.com/press",
    },
    {
        "name": "PrizePicks", "website_url": "https://www.prizepicks.com/", "ticker": "", "cik": "",
        "industry": "Sports-entertainment technology", "ownership": "private", "headquarters": "Atlanta, Georgia",
        "target_service": "Financial planning, management reporting, and transaction-related finance research", "outreach_stage": "research",
        "service_fit_score": 22, "trigger_score": 16, "reachability_score": 8, "practical_fit_score": 10,
        "next_action": "Keep in research and review public company and ownership information before any outreach decision.",
        "factual_context": "On January 16, 2026, Allwyn announced it completed acquisition of a 62.3% stake in PrizePicks for $1.533 billion.",
        "context_url": "https://www.allwyn.com/investors-news/allwyn-completes-acquisition-of-majority-stake-in-prizepicks",
        "notes": "Research lead only. The completed majority acquisition does not establish a current advisory need. Sources: https://www.prizepicks.com/about",
    },
    {
        "name": "Azalea Health", "website_url": "https://azaleahealth.com/", "ticker": "", "cik": "",
        "industry": "Healthcare technology, EHR, practice management, and revenue-cycle software", "ownership": "private", "headquarters": "Atlanta, Georgia",
        "target_service": "Strategic finance, planning and forecasting, KPI/reporting, and capital-planning research", "outreach_stage": "research",
        "service_fit_score": 24, "trigger_score": 7, "reachability_score": 11, "practical_fit_score": 10,
        "next_action": "Verify current ownership and public evidence of service fit before deciding whether to pursue outreach.",
        "factual_context": "Azalea Health announced on October 28, 2026 that a CEO transition took effect October 5 and its founder assumed the chief strategy officer role.",
        "context_url": "https://azaleahealth.com/press-release/arman-samani-ceo/",
        "notes": "Research lead only. The leadership transition is not finance-specific and does not establish a need for CFO support. Sources: https://azaleahealth.com/about | https://www.llrpartners.com/portfolio-company/azalea-health/",
    },
    {
        "name": "Brightwell Payments, Inc.", "website_url": "https://www.brightwell.com/", "ticker": "", "cik": "",
        "industry": "Financial technology and payments", "ownership": "private", "headquarters": "Atlanta, Georgia",
        "target_service": "Financial planning, reporting, and strategic-finance research", "outreach_stage": "research",
        "service_fit_score": 24, "trigger_score": 7, "reachability_score": 8, "practical_fit_score": 9,
        "next_action": "Verify the relevant legal entity and ownership perimeter before considering any outreach.",
        "factual_context": "Marcura announced on August 7, 2025 that it acquired Brightwell Navigator, Brightwell's maritime crew payroll and payment-services division.",
        "context_url": "https://marcura.com/resources/blog/marcura-acquires-brightwell-navigator",
        "notes": "Research lead only. The dated, division-specific transaction is not evidence of a current finance need. Sources: https://www.brightwell.com/privacy-policy | https://usa.visa.com/supporting-info/visa-direct/visa-direct-find-a-partner-brightwell.html",
    },
)


def _source_key(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")
    return f"radar-catalog-{CATALOG_VERSION}-{slug}"


def install_account_radar_targets(db: Session) -> dict:
    """Create only missing accounts and their factual context signals.

    Existing user-created or previously imported records are intentionally never
    overwritten. This avoids replacing a user's notes, scores, stage, or contacts.
    """
    existing = {account.name.casefold(): account for account in db.scalars(select(Account)).all()}
    created: list[str] = []
    retained: list[str] = []
    signals_added = 0
    for item in ACCOUNT_TARGETS:
        account = existing.get(item["name"].casefold())
        if account is None:
            account = Account(
                name=item["name"], website_url=item["website_url"], ticker=item["ticker"], cik=item["cik"],
                industry=item["industry"], ownership=item["ownership"], headquarters=item["headquarters"],
                target_service=item["target_service"], outreach_stage=item["outreach_stage"],
                service_fit_score=item["service_fit_score"], trigger_score=item["trigger_score"],
                reachability_score=item["reachability_score"], practical_fit_score=item["practical_fit_score"],
                next_action=item["next_action"], notes=item["notes"],
            )
            db.add(account)
            db.flush()
            created.append(account.name)
        else:
            retained.append(account.name)
        source_key = _source_key(item["name"])
        signal = db.scalar(select(AccountSignal).where(AccountSignal.account_id == account.id, AccountSignal.source_key == source_key))
        if signal is None:
            signal = AccountSignal(
                account_id=account.id, source_type="public_research", source_key=source_key,
                category="public_company_context", title="Public company context for research", summary=item["factual_context"],
                source_url=item["context_url"], observed_at=datetime.now(timezone.utc), weight=item["trigger_score"],
            )
            db.add(signal)
            signals_added += 1
    db.commit()
    return {"created": created, "retained": retained, "signals_added": signals_added, "total": len(ACCOUNT_TARGETS), "catalog_version": CATALOG_VERSION}
