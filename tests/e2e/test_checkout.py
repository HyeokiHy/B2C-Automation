"""주문 과정 화면: 로그인 → 청구지 주소 → 결제 → 주문 완료

주문하면 상품의 재고가 줄고 계정을 지울 수 없게 된다. 그래서 주문을 끝까지 하는 테스트는 필요한 것만 두고
customer 계정 하나로 주문한다. 나머지는 주문을 확정하기 전까지만 확인한다.
"""

import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from decimal import Decimal

import allure
import pytest
from playwright.sync_api import Page, Request, Route, expect

from tests.e2e.helpers import precondition
from toolshop.api import ApiClient
from toolshop.pages.account_pages import InvoicePage, InvoicesPage
from toolshop.pages.checkout_page import CheckoutPage
from toolshop.pages.header import Header
from toolshop.pages.login_page import LoginPage
from toolshop.pages.product_page import ProductPage as ProductDetailPage
from toolshop.schemas import InvoiceListItem, ProductListItem
from toolshop.schemas import Page as ListPage
from toolshop.users import Account, bearer, get_token

pytestmark = [pytest.mark.e2e, allure.feature("주문 과정 화면")]

ADDRESS_FIELDS = ("country", "postal_code", "house_number", "street", "city", "state")
CREDIT_CARD = {
    "credit_card_number": "1111-2222-3333-4444",
    "expiration_date": "12/2099",
    "cvv": "123",
    "card_holder_name": "QA Tester",
}


@pytest.fixture
def signed_in_account(customer: Account) -> Account:
    """주문한 계정은 삭제할 수 없어, 주문 전용 계정을 함께 쓴다."""
    return customer


def add_to_cart_and_open(
    page: Page, product: ProductListItem, *, quantity: int = 1, signed_in: bool = False
) -> CheckoutPage:
    detail, header = ProductDetailPage(page), Header(page)
    detail.open(product.id)
    detail.set_quantity(str(quantity))
    detail.add_to_cart()
    expect(header.cart_quantity).to_have_text(str(quantity))
    if signed_in:
        with profile_loaded(page):
            header.open_cart()
    else:
        header.open_cart()
    return CheckoutPage(page)


@contextmanager
def profile_loaded(page: Page) -> Iterator[None]:
    """안에서 한 조작으로 사이트가 프로필을 불러올 때까지 기다린다.

    프로필이 늦게 도착하면 그 사이 입력한 주소를 덮어쓴다(BUG-014).
    로그인한 상태면 장바구니를 열 때, 주문 과정에서 로그인하면 주소 단계로 넘어갈 때 불러온다.
    """
    # 로그인할 때 나간 요청의 응답이 늦게 올 수 있어, 응답이 아니라 이 조작으로 나간 요청을 기준으로 기다린다.
    requests: list[Request] = []

    def is_profile(request: Request) -> bool:
        return request.url.endswith("/users/me") and request.method == "GET"

    def record(request: Request) -> None:
        if is_profile(request):
            requests.append(request)

    page.on("request", record)
    with page.expect_request(is_profile):
        yield
    page.remove_listener("request", record)
    for request in requests:
        request.response()


def look_up_billing_address(checkout: CheckoutPage, billing: dict[str, str]) -> None:
    checkout.look_up_address(billing["billing_country"], billing["billing_postal_code"], "1")
    for name in ("street", "city", "state"):
        expect(checkout.field(name)).to_have_value(billing[f"billing_{name}"])


@pytest.fixture
def open_payment(
    signed_in_page: Page, products: list[ProductListItem], billing: dict[str, str]
) -> Callable[[], CheckoutPage]:
    """로그인한 상태로 상품 1개를 담고 결제 단계까지 가는 함수."""

    def go() -> CheckoutPage:
        checkout = add_to_cart_and_open(signed_in_page, products[0], signed_in=True)
        checkout.proceed_from_cart()
        checkout.proceed_from_sign_in()
        look_up_billing_address(checkout, billing)
        checkout.proceed_from_address()
        expect(checkout.payment_method).to_be_visible()
        return checkout

    return go


@allure.title("로그인하지 않고 담은 상품을 주문 과정에서 로그인해 주문할 수 있음")
def test_guest_cart_can_be_ordered_after_login_during_checkout(
    page: Page, products: list[ProductListItem], customer: Account, billing: dict[str, str]
) -> None:
    product = products[0]
    checkout = add_to_cart_and_open(page, product, quantity=2)

    checkout.proceed_from_cart()
    LoginPage(page).login(customer.email, customer.password)
    expect(checkout.signed_in_message).to_be_visible()
    with profile_loaded(page):
        checkout.proceed_from_sign_in()

    look_up_billing_address(checkout, billing)
    checkout.proceed_from_address()

    checkout.choose_payment("credit-card")
    checkout.fill_payment(CREDIT_CARD)
    checkout.check_payment()
    expect(checkout.payment_success).to_have_text("Payment was successful")
    checkout.confirm_order()

    expect(checkout.confirmation).to_have_text(re.compile(r"^Thanks for your order! Your invoice number is INV-\d+\.$"))
    expect(Header(page).cart_quantity).to_have_count(0)
    number = checkout.invoice_number()

    invoices, invoice = InvoicesPage(page), InvoicePage(page)
    invoices.open()
    invoices.open_details(number)
    price = Decimal(str(product.price))
    expected = {
        "invoice-number": number,
        "total": f"$ {price * 2:,.2f}",
        "street": billing["billing_street"],
        "postal_code": billing["billing_postal_code"],
        "city": billing["billing_city"],
        "state": billing["billing_state"],
        "country": billing["billing_country"],
        "payment-method": "Credit Card",
    }
    for name, value in expected.items():
        expect(invoice.field(name)).to_have_value(value)
    expect(invoice.lines).to_have_count(1)
    expect(invoice.lines.get_by_role("cell")).to_have_text(
        ["2", product.name, f"${price:,.2f}", f"${price * 2:,.2f}"],
    )


@allure.title("주소를 모두 채워야 결제 단계로 갈 수 있음")
def test_payment_step_requires_complete_address(
    signed_in_page: Page, products: list[ProductListItem], billing: dict[str, str]
) -> None:
    checkout = add_to_cart_and_open(signed_in_page, products[0], signed_in=True)
    checkout.proceed_from_cart()
    checkout.proceed_from_sign_in()
    expect(checkout.address_submit).to_be_disabled()

    look_up_billing_address(checkout, billing)
    expect(checkout.address_submit).to_be_enabled()

    for name in ADDRESS_FIELDS[1:]:
        with allure.step(f"{name}만 비움"):
            value = checkout.field(name).input_value()
            checkout.field(name).fill("")
            expect(checkout.address_submit).to_be_disabled()
            checkout.field(name).fill(value)
            expect(checkout.address_submit).to_be_enabled()


@pytest.fixture
def open_saved_address(
    page: Page, api: ApiClient, user: Account, products: list[ProductListItem]
) -> Callable[[dict[str, str]], CheckoutPage]:
    """프로필에 주소를 저장하고, 그 계정으로 주소 단계까지 가는 함수."""

    def go(address: dict[str, str]) -> CheckoutPage:
        profile = {"first_name": "QA", "last_name": "Tester", "email": user.email, "phone": "0612345678"}
        headers = bearer(get_token(api, user))
        res = api.put(f"/users/{user.id}", headers=headers, data=profile | {"address": address})
        assert res.status == 200, res.text()

        checkout = add_to_cart_and_open(page, products[0])
        checkout.proceed_from_cart()
        LoginPage(page).login(user.email, user.password)
        expect(checkout.signed_in_message).to_be_visible()
        checkout.proceed_from_sign_in()
        return checkout

    return go


@pytest.fixture
def saved_address(billing: dict[str, str]) -> dict[str, str]:
    """프로필에 저장할 주소. 우편번호 조회 결과와 같은 주소다."""
    address = {name: billing[f"billing_{name}"] for name in ("country", "postal_code", "street", "city", "state")}
    return address | {"house_number": "7"}


@allure.title("프로필에 저장한 주소가 청구지 주소에 채워짐")
def test_saved_profile_address_is_prefilled(
    open_saved_address: Callable[[dict[str, str]], CheckoutPage], saved_address: dict[str, str]
) -> None:
    checkout = open_saved_address(saved_address)

    for name, value in saved_address.items():
        expect(checkout.field(name)).to_have_value(value)
    expect(checkout.address_submit).to_be_enabled()


@allure.title("결제 수단마다 결제를 확인하면 주문을 확정할 수 있음 [{param_id}]")
@pytest.mark.parametrize(
    ("method", "details"),
    [
        pytest.param(
            "bank-transfer",
            {"bank_name": "Test Bank", "account_name": "QA Tester", "account_number": "123456789"},
            id="bank-transfer",
        ),
        pytest.param("cash-on-delivery", {}, id="cash-on-delivery"),
        pytest.param("credit-card", CREDIT_CARD, id="credit-card"),
        pytest.param("buy-now-pay-later", {"monthly_installments": "6"}, id="buy-now-pay-later"),
        pytest.param(
            "gift-card",
            {"gift_card_number": "ABCD1234EFGH5678", "validation_code": "AB12"},
            id="gift-card",
        ),
    ],
)
def test_order_can_be_confirmed_after_payment_check(
    open_payment: Callable[[], CheckoutPage], method: str, details: dict[str, str]
) -> None:
    checkout = open_payment()
    expect(checkout.payment_submit).to_be_disabled()

    checkout.choose_payment(method)
    checkout.fill_payment(details)
    expect(checkout.payment_submit).to_have_text("Check payment")
    checkout.check_payment()

    expect(checkout.payment_success).to_have_text("Payment was successful")
    expect(checkout.payment_submit).to_have_text("Confirm")
    expect(checkout.payment_submit).to_be_enabled()


@allure.title("결제 정보의 형식이 잘못되면 안내하고 결제를 확인할 수 없음 [{param_id}]")
@pytest.mark.parametrize(
    ("method", "details", "errors"),
    [
        pytest.param(
            "bank-transfer",
            {"bank_name": "B4nk", "account_name": "QA!", "account_number": "abc"},
            [
                "Bank name can only contain letters and spaces.",
                "Account name can contain letters, numbers, spaces, periods, apostrophes, and hyphens.",
                "Account number must be numeric.",
            ],
            id="bank-transfer",
        ),
        pytest.param(
            "credit-card",
            {"credit_card_number": "1234", "expiration_date": "01/2020", "cvv": "12"},
            [
                "Invalid card number format.",
                "Expiration date must be in the future.",
                "CVV must be 3 or 4 digits.",
            ],
            id="credit-card",
        ),
        pytest.param(
            "gift-card",
            {"gift_card_number": "ABC123", "validation_code": "A1"},
            [
                "Please enter a valid gift card number: exactly 16 letters and/or digits.",
                "Please enter a valid validation code: exactly 4 letters and/or digits.",
            ],
            id="gift-card",
        ),
    ],
)
def test_invalid_payment_details_show_errors_and_block_payment_check(
    signed_in_page: Page,
    open_payment: Callable[[], CheckoutPage],
    method: str,
    details: dict[str, str],
    errors: list[str],
) -> None:
    checkout = open_payment()

    checkout.choose_payment(method)
    checkout.fill_payment(details)

    for error in errors:
        expect(signed_in_page.get_by_text(error, exact=True)).to_be_visible()
    expect(checkout.payment_submit).to_be_disabled()


@allure.title("주문 확정을 두 번 눌러도 주문은 한 건만 생김")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-011: 주문 확정을 두 번 누르면 주문이 두 건 생김")
def test_double_click_on_confirm_creates_single_order(
    api: ApiClient, signed_in_page: Page, token: str, open_payment: Callable[[], CheckoutPage]
) -> None:
    def invoice_count() -> int:
        res = api.get("/invoices", headers=bearer(token))
        assert res.status == 200, res.text()
        return ListPage[InvoiceListItem].model_validate(res.json()).total

    orders: list[Request] = []

    def record(request: Request) -> None:
        if request.method == "POST" and request.url.endswith("/invoices"):
            orders.append(request)

    with precondition():
        checkout = open_payment()
        checkout.choose_payment("cash-on-delivery")
        checkout.check_payment()
        expect(checkout.payment_submit).to_have_text("Confirm")
        before = invoice_count()
        signed_in_page.on("request", record)

        with allure.step("주문 확정을 두 번 누름"):
            checkout.payment_submit.dblclick()
        expect(checkout.confirmation).to_be_visible()
        # 완료 문구는 첫 주문의 응답에 나온다. 주문 건수를 세기 전에 보낸 요청이 모두 끝나기를 기다린다.
        for order in orders:
            assert order.response(), "주문 요청이 실패함"
        after = invoice_count()

    assert after - before == 1


@allure.title("결제 수단을 바꾸면 결제를 다시 확인해야 함")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-012: 결제 수단을 바꿔도 결제 확인 결과가 남음")
def test_changing_payment_method_requires_new_payment_check(open_payment: Callable[[], CheckoutPage]) -> None:
    with precondition():
        checkout = open_payment()
        checkout.choose_payment("cash-on-delivery")
        checkout.check_payment()
        expect(checkout.payment_submit).to_have_text("Confirm")
        checkout.choose_payment("credit-card")
        expect(checkout.field("credit_card_number")).to_have_value("")

    expect(checkout.payment_submit).to_have_text("Check payment")


@allure.title("카드 소유자 이름이 거부되면 이유를 안내함")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-013: 카드 소유자 이름의 오류 안내가 비어 있음")
def test_rejected_card_holder_name_shows_reason(open_payment: Callable[[], CheckoutPage]) -> None:
    with precondition():
        checkout = open_payment()
        checkout.choose_payment("credit-card")
        checkout.fill_payment(CREDIT_CARD | {"card_holder_name": "O'Brien"})
        expect(checkout.payment_submit).to_be_disabled()
        expect(checkout.field_error("card_holder_name")).to_be_visible()

    expect(checkout.field_error("card_holder_name")).to_have_text(re.compile(r"\S"))


@allure.title("프로필이 늦게 도착해도 입력한 주소가 유지됨")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-014: 늦게 온 프로필이 입력한 주소를 덮어씀")
def test_late_profile_response_keeps_entered_address(
    page: Page, products: list[ProductListItem], user: Account, billing: dict[str, str]
) -> None:
    held: list[Route] = []
    with precondition():
        checkout = add_to_cart_and_open(page, products[0])
        checkout.proceed_from_cart()
        LoginPage(page).login(user.email, user.password)
        expect(checkout.signed_in_message).to_be_visible()

        page.route("**/users/me", held.append)
        checkout.proceed_from_sign_in()
        look_up_billing_address(checkout, billing)
        expect(checkout.address_submit).to_be_enabled()
        assert held, "주소 단계에서 프로필을 요청하지 않음"

        with allure.step("붙잡아 둔 프로필 요청을 보냄"):
            for route in held:
                route.continue_()
            for route in held:
                route.request.response()
        # 응답이 화면에 반영될 때까지 기다린다. 반영되지 않는 것이 정상이라 기다릴 화면 변화가 없다.
        page.wait_for_timeout(1000)

    expect(checkout.field("postal_code")).to_have_value(billing["billing_postal_code"])
    expect(checkout.address_submit).to_be_enabled()


@allure.title("저장한 주소가 우편번호 조회 결과와 달라도 유지됨")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-015: 저장한 주소가 우편번호 조회 결과로 바뀜")
def test_saved_address_is_kept_when_it_differs_from_postcode_lookup(
    page: Page, open_saved_address: Callable[[dict[str, str]], CheckoutPage], saved_address: dict[str, str]
) -> None:
    saved = saved_address | {"street": "Saved Street", "city": "Saved City"}
    with precondition():
        checkout = open_saved_address(saved)
        expect(checkout.field("postal_code")).to_have_value(saved["postal_code"])
    # 저장한 주소가 잠깐 보였다가 바뀐다. 조회하지 않는 것이 정상일 수 있어 특정 요청을 기다리지 않는다.
    page.wait_for_timeout(2500)

    expect(checkout.field("street")).to_have_value(saved["street"])
    expect(checkout.field("city")).to_have_value(saved["city"])
