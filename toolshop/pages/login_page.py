"""로그인 화면."""

import allure
from playwright.sync_api import Page


class LoginPage:
    def __init__(self, page: Page) -> None:
        self._page = page
        self.email_error = page.get_by_test_id("email-error")
        self.password_error = page.get_by_test_id("password-error")
        self.login_error = page.get_by_test_id("login-error")

    def open(self) -> None:
        with allure.step("로그인 화면 열기"):
            self._page.goto("/auth/login")

    def login(self, email: str, password: str) -> None:
        with allure.step(f"로그인: {email or '(이메일 없음)'}"):
            self._page.get_by_test_id("email").fill(email)
            self._page.get_by_test_id("password").fill(password)
            self._page.get_by_test_id("login-submit").click()
