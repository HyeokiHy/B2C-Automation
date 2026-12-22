"""홈 화면: 상품 목록, 정렬, 필터, 검색, 페이지 이동."""

import allure
from playwright.sync_api import Locator, Page


class HomePage:
    def __init__(self, page: Page) -> None:
        self._page = page
        self.cards = page.locator("a[data-test^='product-']")
        self.names = page.get_by_test_id("product-name")
        self.prices = page.get_by_test_id("product-price")
        self.sort_select = page.get_by_test_id("sort")
        self.search_caption = page.get_by_test_id("search-caption")
        self.no_results = page.get_by_test_id("no-results")
        # 현재 페이지에는 data-test나 aria-current가 없어 class로 찾는다.
        self.active_page = page.locator(".pagination .active")
        self.next_page = page.locator(".pagination li", has=page.get_by_test_id("pagination-next"))

    def load(self) -> None:
        """화면을 연다. 사이트가 정상 응답을 주지 않으면 원인을 알 수 있는 오류를 낸다."""
        with allure.step("홈 화면 열기"):
            res = self._page.goto("/")
            if res is None or not res.ok:
                status = "응답 없음" if res is None else res.status
                raise RuntimeError(f"사이트가 열리지 않음: {status}, 제목 {self._page.title()!r}")

    def open(self) -> None:
        """화면을 열고 첫 목록이 나올 때까지 기다린다.

        목록이 나오기 전에 조작하면 늦게 온 첫 응답이 결과를 덮어쓴다(BUG-008).
        """
        self.load()
        self.names.first.wait_for()

    def names_of_out_of_stock(self) -> Locator:
        """품절 표시가 있는 상품의 이름."""
        return self.cards.filter(has=self._page.get_by_test_id("out-of-stock")).get_by_test_id("product-name")

    def go_to_page(self, number: int) -> None:
        with allure.step(f"{number}페이지로 이동"):
            self._page.get_by_role("button", name=f"Page-{number}", exact=True).click()

    def sort_by(self, value: str) -> None:
        """value는 '항목,방향' 형식이다. 예: price,asc"""
        with allure.step(f"정렬 선택: {value}"):
            self.sort_select.select_option(value)

    def filter_checkbox(self, label: str) -> Locator:
        """왼쪽 필터의 카테고리, 브랜드, 친환경 체크박스."""
        return self._page.get_by_role("checkbox", name=label, exact=True)

    def filter_by(self, label: str) -> None:
        with allure.step(f"필터 선택: {label}"):
            self.filter_checkbox(label).check()

    def search(self, keyword: str) -> None:
        with allure.step(f"검색: {keyword}"):
            self._page.get_by_test_id("search-query").fill(keyword)
            self._page.get_by_test_id("search-submit").click()

    def reset_search(self) -> None:
        with allure.step("검색 초기화"):
            self._page.get_by_test_id("search-reset").click()

    def open_product(self, name: str) -> None:
        with allure.step(f"상품 선택: {name}"):
            self.cards.filter(has=self._page.get_by_role("heading", name=name, exact=True)).click()
