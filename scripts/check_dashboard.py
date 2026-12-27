"""Run with Python Playwright and a local Chromium installation."""

import json
from pathlib import Path
from shutil import which

from playwright.sync_api import sync_playwright


def check(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 850}, reduced_motion="reduce")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda request: errors.append(request.url)
            if not request.url.startswith("file:") else None)
    page.goto(Path("demo/index.html").resolve().as_uri())
    sample = json.loads(Path("demo/sample.js").read_text().split(" = ", 1)[1].strip()[:-1])
    accepted = sample["accepted"]
    assert page.locator(".row").count() == len(accepted) == 67
    page.locator("summary").focus()
    page.keyboard.press("Enter")
    assert page.locator("#record").is_visible()
    assert "ERR" in page.locator("#record").inner_text()
    page.locator("#range").select_option(index=2)
    page.locator("#severity").select_option("ERROR")
    expected = [row for row in accepted if row["time"].startswith("15") and row["severity"] == "ERROR"]
    assert page.locator(".row").count() == len(expected)
    page.locator("#play").click()
    assert "Before 67 · After 68" in page.locator("#result").inner_text()
    assert page.locator(".row").count() == len(expected) + 1
    for _ in range(3):
        page.locator("#play").click()
        assert "Before 68 · After 68" in page.locator("#result").inner_text()
        assert page.locator(".row").count() == len(expected) + 1
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator("#reset").click()
    assert page.locator(".row").count() == 67
    assert page.locator("#result").inner_text() == ""
    assert not page.locator("#record").is_visible()
    assert not errors, errors
    print(width, "passed", len(expected), "filtered errors before correction")
    page.close()


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=which("chromium"))
        for width in (320, 390, 1280):
            check(browser, width)
        browser.close()
