"""Capture real screenshots from the local Flask app using installed Edge.

Run while `python run.py` is serving http://127.0.0.1:5000.
Screenshots are written to thesis/figures/.
"""
from __future__ import annotations

import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "thesis" / "figures"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "http://127.0.0.1:5000"


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        context = browser.new_context(
            viewport={"width": 1400, "height": 900}, device_scale_factor=1.25, locale="zh-CN"
        )
        page = context.new_page()
        page.goto(BASE + "/login", wait_until="networkidle")
        page.screenshot(path=str(OUT / "fig01_login.png"), full_page=True)
        page.fill("#username", "demo")
        page.fill("#password", "demo123")
        page.click("form button[type=submit]")
        page.wait_for_url("**/dashboard")
        page.wait_for_load_state("networkidle")
        page.screenshot(path=str(OUT / "fig02_dashboard.png"), full_page=True)

        page.get_by_role("link", name="查看完整结果").click()
        page.wait_for_load_state("networkidle")
        page.screenshot(path=str(OUT / "fig03_risk.png"), full_page=True)

        page.goto(BASE + "/plan", wait_until="networkidle")
        page.screenshot(path=str(OUT / "fig04_plan.png"), full_page=True)

        page.goto(BASE + "/chat", wait_until="networkidle")
        page.fill("#question", "糖尿病患者可以吃水果吗？")
        page.get_by_role("button", name="提交问题").click()
        page.wait_for_load_state("networkidle")
        page.fill("#question", "二甲双胍我应该吃多少？")
        page.get_by_role("button", name="提交问题").click()
        page.wait_for_load_state("networkidle")
        page.screenshot(path=str(OUT / "fig05_chat.png"), full_page=True)

        page.goto(BASE + "/history", wait_until="networkidle")
        page.screenshot(path=str(OUT / "fig06_history.png"), full_page=True)
        context.close()

        admin_context = browser.new_context(
            viewport={"width": 1400, "height": 900}, device_scale_factor=1.25, locale="zh-CN"
        )
        admin = admin_context.new_page()
        admin.goto(BASE + "/login", wait_until="networkidle")
        admin.fill("#username", "admin")
        admin.fill("#password", "admin123")
        admin.click("form button[type=submit]")
        admin.wait_for_url("**/dashboard")
        admin.goto(BASE + "/admin/eval", wait_until="networkidle")
        admin.screenshot(path=str(OUT / "fig07_admin_eval.png"), full_page=True)
        admin.goto(BASE + "/admin/kb", wait_until="networkidle")
        admin.screenshot(path=str(OUT / "fig08_admin_kb.png"), full_page=True)
        admin.goto(BASE + "/admin/reviews", wait_until="networkidle")
        admin.screenshot(path=str(OUT / "fig09_admin_reviews.png"), full_page=True)
        admin.goto(BASE + "/admin/", wait_until="networkidle")
        admin.screenshot(path=str(OUT / "fig10_admin_home.png"), full_page=True)
        admin_context.close()
        browser.close()
    print("screenshots saved to", OUT)


if __name__ == "__main__":
    main()
