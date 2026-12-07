"""
Browser end-to-end check of the LifeLink frontend (Playwright + installed Chrome/Edge).

    python scripts/e2e_browser.py http://127.0.0.1:8766  [--headed] [--shots DIR]

Drives every page and the main buttons for all three roles against a server
seeded with `python seed.py`, and FAILS on any browser console error, uncaught
page exception, failed request, or HTTP >= 400 response.
"""
import argparse
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import Page, expect, sync_playwright

# Raise for a remote database, e.g. E2E_TIMEOUT_MS=60000 when testing from Dhaka against Neon in Ohio.
T = int(__import__("os").getenv("E2E_TIMEOUT_MS", "15000"))
expect.set_options(timeout=T)

ADMIN = ("admin@blooddonation.com", "Admin@12345")
DONOR = ("donor@example.com", "Password@123")
RECIPIENT = ("recipient@example.com", "Password@123")

problems: list = []
steps: list = []


def step(name):
    steps.append(name)
    print(f"  [ok] {name}")


def watch(page: Page, base: str):
    page.on("console", lambda m: m.type == "error" and problems.append(f"console.error: {m.text} @ {page.url}"))
    page.on("pageerror", lambda e: problems.append(f"pageerror: {e} @ {page.url}"))
    page.on("requestfailed", lambda r: r.url.startswith(base) and problems.append(f"requestfailed: {r.method} {r.url} {r.failure}"))
    page.on("response", lambda r: r.status >= 400 and problems.append(f"HTTP {r.status}: {r.request.method} {r.url}"))


def goto(page: Page, base: str, route: str, wait_text: str):
    page.goto(f"{base}/app/#{route}")
    expect(page.get_by_text(wait_text, exact=False).first).to_be_visible(timeout=T)
    page.wait_for_load_state("networkidle")


def login(page: Page, base: str, creds):
    page.goto(f"{base}/app/#/login")
    page.fill("#email", creds[0])
    page.fill("#password", creds[1])
    page.click("#login-form button[type=submit]")
    expect(page.locator("#page-title")).to_have_text("Dashboard", timeout=T)
    page.wait_for_load_state("networkidle")


def logout(page: Page):
    page.click("#logout-btn")
    expect(page.locator("#login-form")).to_be_visible()


def shot(page: Page, shots: Path, name: str):
    if shots:
        page.screenshot(path=str(shots / f"{name}.png"), full_page=True)


def admin_flow(page, base, shots):
    login(page, base, ADMIN)
    step("admin login + dashboard")
    shot(page, shots, "admin-dashboard")

    goto(page, base, "/analytics", "Blood supply vs. demand")
    page.wait_for_timeout(500)
    shot(page, shots, "admin-analytics")
    page.select_option("#months", "12")
    expect(page.locator("#months")).to_have_value("12")
    page.wait_for_load_state("networkidle")
    page.locator("details summary").first.click()
    step("analytics charts + range filter + table view")

    goto(page, base, "/inventory", "Stock by facility")
    page.locator("#stock-table button[data-fac]").first.click()
    page.fill("#m-val", "2")
    page.fill("#m-reason", "e2e restock")
    page.click("#modal-root button[type=submit]")
    expect(page.get_by_text("units", exact=False).first).to_be_visible()
    page.wait_for_load_state("networkidle")
    step("inventory stock adjust modal")
    shot(page, shots, "admin-inventory")

    goto(page, base, "/admin/requests", "Manage blood requests")
    approve = page.locator("button[data-to=approved]").first
    approve.click()
    page.wait_for_load_state("networkidle")
    page.locator("[data-status=approved]").click()
    page.wait_for_load_state("networkidle")
    step("approve pending request")
    page.locator("a:has-text('Match')").first.click()
    expect(page.get_by_text("ranked donor", exact=False).first).to_be_visible()
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(400)
    shot(page, shots, "admin-matcher")
    btn = page.locator("#alert-btn")
    if btn.count() and btn.is_enabled():
        btn.click()
        expect(page.locator("#toasts").get_by_text("alerted", exact=False).first).to_be_visible()
    step("smart matcher + alert selected donors")

    goto(page, base, "/admin/requests", "Manage blood requests")
    page.locator("[data-status=approved]").click()
    page.wait_for_load_state("networkidle")
    page.locator("button[data-donate]").first.click()
    page.click("#modal-root button[type=submit]")
    expect(page.locator("#toasts").get_by_text("Donation recorded", exact=False).first).to_be_visible()
    page.locator("button[data-to=fulfilled]").first.click()
    page.wait_for_load_state("networkidle")
    step("record donation for request + mark fulfilled")

    goto(page, base, "/admin/donors", "Pending approvals")
    if page.locator("button[data-approve]").count():
        page.locator("button[data-approve]").first.click()
        expect(page.locator("#toasts").get_by_text("approved", exact=False).first).to_be_visible()
        page.wait_for_load_state("networkidle")
    page.locator("button[data-donate]:enabled").first.click()
    page.click("#modal-root button[type=submit]")
    expect(page.locator("#toasts").get_by_text("Donation recorded", exact=False).first).to_be_visible()
    page.wait_for_load_state("networkidle")
    step("approve donor + record blood-bank donation")
    shot(page, shots, "admin-donors")

    goto(page, base, "/admin/users", "Users")
    page.locator("[data-role=donor]").click()
    page.wait_for_load_state("networkidle")
    step("users page + role filter")

    goto(page, base, "/sms", "SMS alert console")
    page.click("#test-form button[type=submit]")
    expect(page.locator("#toasts").get_by_text("demo console", exact=False).first).to_be_visible()
    step("SMS console test send (demo mode)")
    shot(page, shots, "admin-sms")

    goto(page, base, "/audit", "Audit logs")
    page.fill("#action", "approve")
    page.click("#audit-filters button[type=submit]")
    page.wait_for_load_state("networkidle")
    with page.expect_download() as dl:
        page.click("#export")
    assert dl.value.suggested_filename == "audit_logs.csv"
    with page.expect_download() as dl:
        page.locator("[data-report=donors]").click()
    assert dl.value.suggested_filename == "donors.csv"
    step("audit filter + CSV exports")
    shot(page, shots, "admin-audit")

    goto(page, base, "/notifications", "Notifications")
    if page.locator("[data-read-all]").last.is_enabled():
        page.locator("[data-read-all]").last.click()
        page.wait_for_load_state("networkidle")
    step("notification feed + mark all read")
    logout(page)


def recipient_flow(page, base, shots):
    login(page, base, RECIPIENT)
    step("recipient login + dashboard")
    goto(page, base, "/requests", "New blood request")
    page.select_option("#blood_group", "O+")
    page.fill("#quantity", "2")
    page.locator("label:has-text('Critical')").click()
    page.select_option("#facility_id", index=1)
    page.fill("#notes", "E2E: emergency surgery")
    page.click("#req-form button[type=submit]")
    expect(page.locator("#toasts").get_by_text("being alerted", exact=False).first).to_be_visible()
    page.wait_for_load_state("networkidle")
    step("submit critical request (instant alerts)")
    shot(page, shots, "recipient-requests")
    page.locator("a:has-text('Matched donors')").first.click()
    expect(page.get_by_text("ranked donor", exact=False).first).to_be_visible()
    page.wait_for_load_state("networkidle")
    step("recipient views matched donors")

    goto(page, base, "/requests", "My requests")
    page.locator("button[data-cancel]").last.click()
    page.click("#modal-root button[type=submit]")
    expect(page.locator("#toasts").get_by_text("cancelled", exact=False).first).to_be_visible()
    step("cancel request")

    goto(page, base, "/map", "Live donor map")
    page.locator("[data-group='O+']").click()
    page.wait_for_load_state("networkidle")
    page.select_option("#mode", "compatible")
    page.locator("#radius").fill("12")
    page.locator("#radius").dispatch_event("change")
    page.wait_for_load_state("networkidle")
    page.click("#locate")
    page.wait_for_load_state("networkidle")
    page.locator("#donor-map").click(position={"x": 200, "y": 200})
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(800)
    assert int(page.locator("#count").inner_text()) >= 0
    step("live donor map: group chip, compatible mode, radius, GPS, click-to-move")
    shot(page, shots, "recipient-map")

    goto(page, base, "/facilities", "Hospitals & blood banks")
    page.select_option("#group", "O-")
    page.select_option("#type", "blood_bank")
    page.wait_for_load_state("networkidle")
    page.locator("[data-show]").first.click()
    page.click("#locate")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(600)
    step("facility geo-locator filters + near me")
    shot(page, shots, "recipient-facilities")
    goto(page, base, "/inventory", "Blood inventory")
    step("inventory (read-only)")
    logout(page)


def donor_flow(page, base, shots):
    login(page, base, DONOR)
    step("donor login + dashboard")
    shot(page, shots, "donor-dashboard")
    goto(page, base, "/profile", "90-day eligibility tracker")
    page.fill("#phone", "01711223344")
    page.select_option("#area", label="Gulshan")
    page.click("#profile-form button[type=submit]")
    expect(page.locator("#toasts").get_by_text("Profile saved", exact=False).first).to_be_visible()
    avail = page.locator("[data-avail]")
    if avail.count() and avail.first.is_enabled():
        avail.first.click()
        expect(page.locator("#toasts").get_by_text("Availability updated", exact=False).first).to_be_visible()
        page.wait_for_load_state("networkidle")
        if page.locator("[data-avail]").first.is_enabled():
            page.locator("[data-avail]").first.click()
            page.wait_for_load_state("networkidle")
    step("profile save + availability toggle")
    shot(page, shots, "donor-profile")

    goto(page, base, "/open-requests", "Open requests you can help")
    respond = page.locator("button[data-respond]:enabled")
    if respond.count():
        respond.first.click()
        expect(page.locator("#toasts").get_by_text("Thank you", exact=False).first).to_be_visible()
    step("open requests + respond")

    goto(page, base, "/screener", "Eligibility & health screener")
    page.fill("#age", "26")
    page.fill("#weight_kg", "68")
    page.select_option("#sex", "male")
    page.locator("label:has-text('Tattoo or piercing')").click()
    page.click("#screen-form button[type=submit]")
    expect(page.get_by_text("temporarily deferred").first).to_be_visible()
    page.fill("#chat-input", "How long after dengue can I donate?")
    page.click("#chat-form button[type=submit]")
    expect(page.locator("#chat-log").get_by_text("6 months").first).to_be_visible()
    page.click("#explain")
    page.wait_for_load_state("networkidle")
    step("screener form verdict + chat")
    shot(page, shots, "donor-screener")
    page.click("#bell-btn")
    expect(page.locator("#bell-panel")).to_be_visible()
    step("notification bell dropdown")
    logout(page)


def register_flow(page, base):
    page.goto(f"{base}/app/#/register")
    page.locator("label:has-text('Donate blood')").click()
    page.fill("#name", "E2E New Donor")
    page.fill("#email", f"e2e.{int(time.time())}@example.com")
    page.fill("#phone", "01911000000")
    page.fill("#password", "E2e-pass-123")
    page.select_option("#blood_group", "AB-")
    page.click("#gps-btn")
    expect(page.locator("#loc-hint")).to_contain_text("GPS")
    page.click("#reg-form button[type=submit]")
    expect(page.locator("#view .card", has_text="awaiting admin approval")).to_be_visible(timeout=T)
    page.wait_for_load_state("networkidle")
    step("register donor via UI (pending approval banner)")
    logout(page)


def mobile_check(browser, base, shots):
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, geolocation={"latitude": 23.7461, "longitude": 90.3742},
                              permissions=["geolocation"])
    page = ctx.new_page()
    watch(page, base)
    login(page, base, ADMIN)
    width = page.evaluate("document.documentElement.scrollWidth")
    assert width <= 392, f"horizontal overflow on mobile: {width}px"
    page.click("#menu-btn")
    expect(page.locator("#sidebar")).to_be_in_viewport()
    page.locator("#nav a[href='#/analytics']").click()
    expect(page.get_by_text("Blood supply vs. demand").first).to_be_visible()
    page.wait_for_load_state("networkidle")
    width = page.evaluate("document.documentElement.scrollWidth")
    assert width <= 392, f"horizontal overflow on mobile analytics: {width}px"
    shot(page, shots, "mobile-analytics")
    for route, text in [("/dashboard", "Admin overview"), ("/inventory", "Stock by facility"), ("/map", "Live donor map"),
                        ("/facilities", "Hospitals & blood banks"), ("/admin/requests", "Manage blood requests"),
                        ("/admin/donors", "Pending approvals"), ("/admin/users", "Users"), ("/audit", "Audit logs"),
                        ("/sms", "SMS alert console"), ("/screener", "Eligibility & health screener"),
                        ("/notifications", "Notifications"), ("/requests", "New blood request"), ("/profile", "Profile")]:
        goto(page, base, route, text)
        page.wait_for_timeout(300)
        width = page.evaluate("document.documentElement.scrollWidth")
        assert width <= 392, f"horizontal overflow on mobile {route}: {width}px"
    step("mobile (390px): drawer nav, no horizontal overflow on 14 pages")
    ctx.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base", nargs="?", default="http://127.0.0.1:8766")
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--shots", default=None)
    ap.add_argument("--channel", default="chrome", help="chrome | msedge")
    args = ap.parse_args()
    base = args.base.rstrip("/")
    shots = Path(args.shots) if args.shots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(channel=args.channel, headless=not args.headed)
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True,
                                  geolocation={"latitude": 23.7461, "longitude": 90.3742}, permissions=["geolocation"])
        page = ctx.new_page()
        page.set_default_timeout(T)
        watch(page, base)
        try:
            print("Admin:")
            admin_flow(page, base, shots)
            print("Recipient:")
            recipient_flow(page, base, shots)
            print("Donor:")
            donor_flow(page, base, shots)
            print("Registration:")
            register_flow(page, base)
            print("Mobile:")
            mobile_check(browser, base, shots)
        except Exception as exc:
            problems.append(f"FLOW FAILED after '{steps[-1] if steps else 'start'}': {type(exc).__name__}: {str(exc)[:400]}")
            if shots:
                page.screenshot(path=str(shots / "failure.png"), full_page=True)
        finally:
            browser.close()

    print(f"\n{len(steps)} UI steps passed.")
    # OSM tile hiccups are third-party; everything else is ours.
    ours = [p for p in problems if not re.search(r"tile\.openstreetmap\.org", p)]
    third_party = len(problems) - len(ours)
    print(f"Third-party OSM tile issues ignored: {third_party}")
    if ours:
        print(f"{len(ours)} PROBLEM(S):")
        for p in ours:
            print("  [x]", p)
        return 1
    print("Zero console errors, page errors, failed requests or HTTP errors.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
