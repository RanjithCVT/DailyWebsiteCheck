import asyncio
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from playwright.async_api import BrowserContext, Page, async_playwright


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pages.base_page import BasePage
from pages.login_Page import LoginPage
from utilities.report import append_run
from utilities.screenshot import capture_page_screenshot


async def _validate_basic_checks(base_page: BasePage, site: dict[str, Any], timeout_ms: int) -> list[str]:
    checks: list[str] = []
    validate = site.get("validate", {})

    selector = validate.get("selector")
    if selector:
        visible = await base_page.is_visible(selector, timeout_ms)
        if not visible:
            raise AssertionError(f"Expected selector not visible: {selector}")
        checks.append(f"selector:{selector}")

    title_contains = validate.get("title_contains")
    if title_contains:
        has_title = await base_page.has_title_contains(title_contains)
        if not has_title:
            raise AssertionError(f"Page title did not contain: {title_contains}")
        checks.append(f"title_contains:{title_contains}")

    url_contains = validate.get("url_contains")
    if url_contains:
        has_url = await base_page.has_url_contains(url_contains)
        if not has_url:
            raise AssertionError(f"URL did not contain: {url_contains}")
        checks.append(f"url_contains:{url_contains}")

    if not checks:
        checks.append("page_loaded")

    return checks


async def _validate_login(page: Page, site: dict[str, Any], timeout_ms: int) -> list[str]:
    checks: list[str] = []
    selectors = site.get("selectors", {})
    credentials = site.get("credentials", {})
    username = credentials.get("username") or site.get("username", "")
    password = credentials.get("password") or site.get("password", "")

    if not username or not password:
        raise ValueError(f"Login is enabled for '{site['name']}' but credentials are missing.")

    login_page = LoginPage(page)
    await login_page.login(str(username), str(password), selectors, timeout_ms)
    checks.append("login_submitted")

    success = site.get("success", {})
    success_selector = success.get("selector")
    success_url_contains = success.get("url_contains")
    success_title_contains = success.get("title_contains")

    if success_selector:
        visible = await login_page.is_visible(success_selector, timeout_ms)
        if not visible:
            raise AssertionError(f"Post-login selector not visible: {success_selector}")
        checks.append(f"login_selector:{success_selector}")

    if success_url_contains:
        has_url = await login_page.has_url_contains(success_url_contains)
        if not has_url:
            raise AssertionError(f"Post-login URL does not contain: {success_url_contains}")
        checks.append(f"login_url_contains:{success_url_contains}")

    if success_title_contains:
        has_title = await login_page.has_title_contains(success_title_contains)
        if not has_title:
            raise AssertionError(f"Post-login title does not contain: {success_title_contains}")
        checks.append(f"login_title_contains:{success_title_contains}")

    if len(checks) == 1:
        checks.append("login_validation_not_configured")

    return checks


async def _run_site_check(
    context: BrowserContext,
    site: dict[str, Any],
    timeout_ms: int,
    screenshot_dir,
    logger,
) -> dict[str, Any]:
    page = await context.new_page()
    base_page = BasePage(page)
    start = time.perf_counter()
    result: dict[str, Any] = {
        "site": site["name"],
        "url": site["url"],
        "status": "FAIL",
        "duration_seconds": 0,
        "checks": [],
        "screenshot": "",
        "error": "",
    }

    try:
        page.set_default_timeout(timeout_ms)
        print(f"[START] {site['name']} -> {site['url']}")
        await base_page.goto_and_wait(site["url"], timeout_ms)
        print(f"[LOADED] {site['name']} -> {page.url}")

        result["checks"].extend(await _validate_basic_checks(base_page, site, timeout_ms))

        if bool(site.get("login", False)):
            result["checks"].extend(await _validate_login(page, site, timeout_ms))

        result["status"] = "PASS"
        result["screenshot"] = await capture_page_screenshot(page, screenshot_dir, site["name"], "pass")
        logger.info("PASS | %s | %s", site["name"], site["url"])
    except Exception as exc:
        result["error"] = str(exc)
        result["screenshot"] = await capture_page_screenshot(page, screenshot_dir, site["name"], "fail")
        logger.error("FAIL | %s | %s | %s", site["name"], site["url"], exc)
        print(f"[FAIL] {site['name']} -> {exc}")
    finally:
        result["duration_seconds"] = round(time.perf_counter() - start, 2)
        await page.close()

    return result


def test_all_websites(websites, settings, logger, report_store):
    async def _run_all_sites() -> list[dict[str, Any]]:
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=settings["headless"],
                slow_mo=settings["slow_mo"],
            )
            context = await browser.new_context(ignore_https_errors=True)
            try:
                tasks = [
                    _run_site_check(
                        context=context,
                        site=site,
                        timeout_ms=settings["base_timeout"],
                        screenshot_dir=settings["screenshot_dir"],
                        logger=logger,
                    )
                    for site in websites
                ]

                total_timeout_seconds = max(
                    60,
                    int(settings["base_timeout"] / 1000) * max(1, len(websites)),
                )
                return await asyncio.wait_for(asyncio.gather(*tasks), timeout=total_timeout_seconds)
            finally:
                await context.close()
                await browser.close()

    results = asyncio.run(_run_all_sites())
    append_run(report_store, results)

    failed = [item for item in results if item["status"] != "PASS"]

    if failed:
        lines = [f"{item['site']} -> {item['error']}" for item in failed]
        pytest.fail("Website checks failed:\n" + "\n".join(lines))