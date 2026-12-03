# Guarded ATS assistance

`ats_draft_fill.py` supports only standard basic fields on Greenhouse- and Lever-style application pages. It never clicks Submit, never enables stealth, and stops if a CAPTCHA is present. It writes a screenshot so the applicant can inspect the draft before manually continuing in their own browser.

Run only after reviewing the generated application packet. The dashboard’s normal workflow is packet export plus a direct hosted-application link.
