"""내 계정 화면: 프로필, 즐겨찾기, 주문 내역."""

import allure
from playwright.sync_api import Locator, Page


class ProfilePage:
    def __init__(self, page: Page) -> None:
        self._page = page
        self.message = page.get_by_role("alert")

    def open(self) -> None:
        with allure.step("프로필 화면 열기"):
            self._page.goto("/account/profile")

    def field(self, name: str) -> Locator:
        """name은 화면의 data-test 값이다. 예: first-name, postal_code"""
        return self._page.get_by_test_id(name)

    def update(self, **values: str) -> None:
        """값을 입력하고 저장한다. first_name처럼 밑줄로 쓴 이름은 화면의 first-name 칸에 넣는다."""
        with allure.step("프로필 저장"):
            for name, value in values.items():
                test_id = name if name == "postal_code" else name.replace("_", "-")
                self.field(test_id).fill(value)
            self._page.get_by_test_id("update-profile-submit").click()

    def change_password(self, current: str, new: str, confirm: str) -> None:
        with allure.step("비밀번호 변경"):
            self.field("current-password").fill(current)
            self.field("new-password").fill(new)
            self.field("new-password-confirm").fill(confirm)
            self._page.get_by_test_id("change-password-submit").click()


class FavoritesPage:
    def __init__(self, page: Page) -> None:
        self._page = page
        self.names = page.get_by_test_id("product-name")
        self.empty_message = page.get_by_text("There are no favorites yet.")

    def open(self) -> None:
        with allure.step("즐겨찾기 화면 열기"):
            self._page.goto("/account/favorites")

    def remove(self, product_name: str) -> None:
        with allure.step(f"즐겨찾기에서 {product_name} 삭제"):
            card = self._page.locator("[data-test^='favorite-']").filter(
                has=self._page.get_by_role("heading", name=product_name, exact=True)
            )
            card.get_by_test_id("delete").click()


class InvoicesPage:
    def __init__(self, page: Page) -> None:
        self._page = page

    def open(self) -> None:
        with allure.step("주문 내역 화면 열기"):
            self._page.goto("/account/invoices")

    def row(self, invoice_number: str) -> Locator:
        number = self._page.get_by_role("cell", name=invoice_number, exact=True)
        return self._page.get_by_role("row").filter(has=number)

    def open_details(self, invoice_number: str) -> None:
        with allure.step(f"주문 {invoice_number} 상세 열기"):
            self.row(invoice_number).get_by_role("link", name="Details").click()


class InvoicePage:
    """주문 상세 화면."""

    def __init__(self, page: Page) -> None:
        self._page = page
        # 첫 행은 표의 제목이다.
        self.lines = page.get_by_role("row").filter(has=page.get_by_role("cell"))

    def field(self, name: str) -> Locator:
        """name은 화면의 data-test 값이다. 예: invoice-number, postal_code"""
        return self._page.get_by_test_id(name)
