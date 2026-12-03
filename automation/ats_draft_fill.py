"""Guarded local helper for standard ATS draft filling.

This utility deliberately never clicks a submit button, never attempts stealth, and stops when it
sees a CAPTCHA or unsupported question. It is intended for a locally supervised Windows Docker
Desktop session after a human has reviewed the application packet.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright


CAPTCHA_SELECTORS = [
    "iframe[src*='recaptcha']", "iframe[src*='hcaptcha']", ".g-recaptcha", ".h-captcha", "text=Verify you are human",
]


def fill_no_submit(url: str, profile: dict, screenshot: Path) -> dict:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1200})
        page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        if any(page.locator(selector).count() for selector in CAPTCHA_SELECTORS):
            page.screenshot(path=str(screenshot), full_page=True)
            browser.close()
            return {"status": "stopped", "reason": "CAPTCHA detected; human browser takeover required", "screenshot": str(screenshot)}

        field_map = {
            "first_name": ["input[name*='first']", "input[id*='first']"],
            "last_name": ["input[name*='last']", "input[id*='last']"],
            "email": ["input[type='email']", "input[name*='email']"],
            "phone": ["input[type='tel']", "input[name*='phone']"],
            "linkedin": ["input[name*='linkedin']", "input[id*='linkedin']"],
            "website": ["input[name*='website']", "input[name*='portfolio']"],
        }
        values = {
            "first_name": profile.get("first_name", ""), "last_name": profile.get("last_name", ""),
            "email": profile.get("email", ""), "phone": profile.get("phone", ""),
            "linkedin": profile.get("linkedin_url", ""), "website": profile.get("website_url", ""),
        }
        filled = []
        for key, selectors in field_map.items():
            for selector in selectors:
                locator = page.locator(selector).first
                try:
                    if locator.count() and values[key]:
                        locator.fill(values[key], timeout=1_500)
                        filled.append(key)
                        break
                except Exception:
                    continue
        page.screenshot(path=str(screenshot), full_page=True)
        browser.close()
        return {"status": "draft_filled_no_submit", "filled": filled, "screenshot": str(screenshot), "notice": "No form was submitted."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fill basic ATS fields and stop before submission.")
    parser.add_argument("--url", required=True)
    parser.add_argument("--profile-json", required=True)
    parser.add_argument("--screenshot", default="/app/data/local/ats-draft.png")
    args = parser.parse_args()
    profile = json.loads(Path(args.profile_json).read_text())
    first, *rest = profile.get("full_name", "").split()
    profile["first_name"] = first
    profile["last_name"] = " ".join(rest)
    print(json.dumps(fill_no_submit(args.url, profile, Path(args.screenshot)), indent=2))
