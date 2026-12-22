"""상품 상세 화면."""

from playwright.sync_api import Page


class ProductPage:
    def __init__(self, page: Page) -> None:
        self.name = page.get_by_test_id("product-name")
        self.price = page.get_by_test_id("unit-price")
        self.category = page.get_by_label("category", exact=True)
        self.brand = page.get_by_label("brand", exact=True)
