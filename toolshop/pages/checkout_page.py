"""주문 과정 화면(/checkout)에서 장바구니 다음 단계: 로그인 확인, 청구지 주소, 결제, 주문 완료."""

import re

import allure
from playwright.sync_api import Locator, Page, Request


class CheckoutPage:
    def __init__(self, page: Page) -> None:
        self._page = page
        self.signed_in_message = page.get_by_text("you are already logged in. You can proceed to checkout.")
        self.address_submit = page.get_by_test_id("proceed-3")
        self.payment_method = page.get_by_test_id("payment-method")
        # 같은 버튼이 결제 확인 전에는 "Check payment", 확인 후에는 "Confirm"이다.
        self.payment_submit = page.get_by_test_id("finish")
        self.payment_success = page.get_by_test_id("payment-success-message")
        self.confirmation = page.locator("#order-confirmation")
        self._profile_requests: list[Request] = []
        page.on("request", self._record_profile_request)

    def _record_profile_request(self, request: Request) -> None:
        if request.url.endswith("/users/me") and request.method == "GET":
            self._profile_requests.append(request)

    def wait_for_profile(self) -> None:
        """지금까지 나간 프로필 요청이 모두 끝날 때까지 기다린다. 주소를 입력하기 전에 부른다.

        프로필이 늦게 도착하면 그 사이 입력한 주소를 덮어쓴다(BUG-014). 요청은 장바구니를 열 때 나가고,
        로그인 상태가 화면에 반영되기 전에 넘어가면 주소 단계에서 한 번 더 나간다.
        """
        for request in self._profile_requests:
            response = request.response()
            if response:
                response.finished()

    def field(self, name: str) -> Locator:
        """name은 화면의 data-test 값이다. 예: postal_code, credit_card_number"""
        return self._page.get_by_test_id(name)

    def field_error(self, name: str) -> Locator:
        # 결제 입력 칸의 오류에는 data-test가 없어, 입력 칸 바로 다음에 나오는 알림으로 찾는다.
        return self._page.locator(f"[data-test='{name}'] + .alert-danger")

    def proceed_from_cart(self) -> None:
        with allure.step("장바구니에서 다음 단계로"):
            self._page.get_by_test_id("proceed-1").click()

    def proceed_from_sign_in(self) -> None:
        with allure.step("로그인 단계에서 다음 단계로"):
            self._page.get_by_test_id("proceed-2").click()

    def look_up_address(self, country: str, postal_code: str, house_number: str) -> None:
        """국가, 우편번호, 번지를 입력한다. 사이트가 조회해 나머지 주소를 채운다."""
        with allure.step(f"주소 조회: {country} {postal_code} {house_number}"):
            self.field("country").select_option(country)
            self.field("postal_code").fill(postal_code)
            self.field("house_number").fill(house_number)
            self.field("house_number").press("Tab")

    def proceed_from_address(self) -> None:
        with allure.step("주소 단계에서 다음 단계로"):
            self.address_submit.click()

    def choose_payment(self, method: str) -> None:
        with allure.step(f"결제 수단 선택: {method}"):
            self.payment_method.select_option(method)

    def fill_payment(self, details: dict[str, str]) -> None:
        with allure.step("결제 정보 입력"):
            for name, value in details.items():
                if name == "monthly_installments":
                    self.field(name).select_option(value)
                else:
                    self.field(name).fill(value)
                    self.field(name).press("Tab")

    def check_payment(self) -> None:
        with allure.step("결제 확인"):
            self.payment_submit.click()

    def confirm_order(self) -> None:
        with allure.step("주문 확정"):
            self.payment_submit.click()

    def invoice_number(self) -> str:
        """주문 완료 문구에 나온 주문 번호."""
        match = re.search(r"INV-\d+", self.confirmation.inner_text())
        assert match, "주문 완료 문구에 주문 번호가 없음"
        return match[0]
