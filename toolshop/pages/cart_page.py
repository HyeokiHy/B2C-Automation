"""장바구니 화면. 주문 과정(/checkout)의 첫 단계다."""

import allure
from playwright.sync_api import Locator, Page


class CartPage:
    def __init__(self, page: Page) -> None:
        self._page = page
        self.names = page.get_by_test_id("product-title")
        self.line_prices = page.get_by_test_id("line-price")
        self.eco_discount = page.get_by_test_id("cart-eco-discount")
        self.total = page.get_by_test_id("cart-total")
        self.empty_message = page.get_by_text("The cart is empty. Nothing to display.")

    def quantity(self, product_name: str) -> Locator:
        return self._row(product_name).get_by_test_id("product-quantity")

    def set_quantity(self, product_name: str, value: str) -> None:
        """수량을 입력하고 입력 칸을 벗어난다. 사이트는 이때 변경을 저장한다."""
        with allure.step(f"{product_name} 수량을 {value}(으)로 변경"):
            self.quantity(product_name).fill(value)
            self.quantity(product_name).press("Tab")

    def remove(self, product_name: str) -> None:
        with allure.step(f"{product_name} 삭제"):
            # 삭제 버튼에는 data-test, 역할, 이름이 없어 class로 찾는다.
            self._row(product_name).locator("a.btn-danger").click()

    def _row(self, product_name: str) -> Locator:
        # "Pliers"가 "Combination Pliers"까지 찾지 않도록 수량 칸의 라벨 전체를 비교한다.
        label = self._page.get_by_label(f"Quantity for {product_name}", exact=True)
        return self._page.get_by_role("row").filter(has=label)
