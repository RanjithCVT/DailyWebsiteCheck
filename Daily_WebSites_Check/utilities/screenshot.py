from datetime import datetime
from pathlib import Path

from playwright.async_api import Error, Page


def _sanitize_filename(text: str) -> str:
	keep = []
	for ch in text.strip().replace(" ", "_"):
		if ch.isalnum() or ch in ("_", "-"):
			keep.append(ch)
	return "".join(keep) or "site"


async def capture_page_screenshot(page: Page, screenshot_dir: Path, site_name: str, suffix: str) -> str:
	timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
	filename = f"{_sanitize_filename(site_name)}_{suffix}_{timestamp}.png"
	target = screenshot_dir / filename
	try:
		await page.screenshot(path=str(target), full_page=True)
		return str(target)
	except Error:
		# If the tab is already closed, keep reporting result without screenshot.
		return ""
