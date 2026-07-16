from playwright.async_api import Error, Page


class BasePage:
	def __init__(self, page: Page) -> None:
		self.page = page

	async def goto_and_wait(self, url: str, timeout_ms: int) -> None:
		await self.page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
		try:
			await self.page.wait_for_load_state("networkidle", timeout=timeout_ms)
		except Error:
			# Some sites never reach networkidle because of polling or analytics calls.
			pass

	async def is_visible(self, selector: str, timeout_ms: int = 5000) -> bool:
		try:
			await self.page.wait_for_selector(selector, state="visible", timeout=timeout_ms)
			return True
		except Error:
			return False

	async def has_url_contains(self, expected: str) -> bool:
		return expected.lower() in self.page.url.lower()

	async def has_title_contains(self, expected: str) -> bool:
		title = await self.page.title()
		return expected.lower() in title.lower()
