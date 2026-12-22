"""상품 상세 화면."""

import allure
from playwright.sync_api import Page


class ProductPage:
    def __init__(self, page: Page) -> None:
        self._page = page
        self.name = page.get_by_test_id("product-name")
        self.price = page.get_by_test_id("unit-price")
        self.category = page.get_by_label("category", exact=True)
        self.brand = page.get_by_label("brand", exact=True)
        self.out_of_stock = page.get_by_test_id("out-of-stock")
        self.quantity = page.get_by_test_id("quantity")
        self.add_button = page.get_by_test_id("add-to-cart")
        self._favorite_button = page.get_by_test_id("add-to-favorites")
        # 장바구니나 즐겨찾기에 담으면 잠깐 나타나는 알림
        self.notification = page.get_by_role("alert")

    def open(self, product_id: str) -> None:
        with allure.step("상품 상세 화면 열기"):
            self._page.goto(f"/product/{product_id}")

    def set_quantity(self, value: str) -> None:
        with allure.step(f"수량 입력: {value}"):
            self.quantity.fill(value)
            self.quantity.press("Tab")

    def add_to_cart(self) -> None:
        with allure.step("장바구니에 담기"):
            self.add_button.click()

    def add_to_favorites(self) -> None:
        with allure.step("즐겨찾기에 추가"):
            self._favorite_button.click()
