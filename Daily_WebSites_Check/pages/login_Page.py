from pages.base_page import BasePage


class LoginPage(BasePage):
	async def login(self, username: str, password: str, selectors: dict[str, str], timeout_ms: int) -> None:
		login_button_selector = selectors.get("loginButton", "")
		username_selector = selectors.get("username", "")
		password_selector = selectors.get("password", "")
		submit_selector = selectors.get("submit", "")

		if not username_selector or not password_selector or not submit_selector:
			raise ValueError("Login selectors must include 'username', 'password', and 'submit'.")

		if login_button_selector:
			await self.page.click(login_button_selector, timeout=timeout_ms)
			await self.page.wait_for_selector(username_selector, state="visible", timeout=timeout_ms)

		await self.page.fill(username_selector, username, timeout=timeout_ms)
		await self.page.fill(password_selector, password, timeout=timeout_ms)
		await self.page.click(submit_selector, timeout=timeout_ms)
