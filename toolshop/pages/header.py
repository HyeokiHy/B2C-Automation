"""모든 화면 위쪽에 있는 메뉴."""

import allure
from playwright.sync_api import Page


class Header:
    def __init__(self, page: Page) -> None:
        self.sign_in = page.get_by_test_id("nav-sign-in")
        self.user_menu = page.get_by_test_id("nav-menu")
        self.cart_quantity = page.get_by_test_id("cart-quantity")
        self._cart = page.get_by_test_id("nav-cart")
        self._sign_out = page.get_by_test_id("nav-sign-out")

    def open_cart(self) -> None:
        with allure.step("장바구니 열기"):
            self._cart.click()

    def sign_out(self) -> None:
        with allure.step("로그아웃"):
            self.user_menu.click()
            self._sign_out.click()
