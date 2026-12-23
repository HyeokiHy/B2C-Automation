"""장바구니 화면: 담기, 수량 변경, 금액 계산, 삭제

기대 금액은 화면이 아니라 API로 받은 상품 가격에서 계산한다.
"""

from collections.abc import Callable
from decimal import ROUND_HALF_UP, Decimal

import allure
import pytest
from playwright.sync_api import Page, expect

from tests.e2e.helpers import precondition
from tests.known_bugs import known_bug
from toolshop.api import ApiClient
from toolshop.pages.cart_page import CartPage
from toolshop.pages.header import Header
from toolshop.pages.login_page import LoginPage
from toolshop.pages.product_page import ProductPage as ProductDetailPage
from toolshop.products import ProductPage, get_all, is_in_stock
from toolshop.schemas import ProductListItem
from toolshop.users import Account

pytestmark = [pytest.mark.e2e, allure.feature("장바구니 화면")]

MAX_QUANTITY = 99


def amount(*lines: tuple[ProductListItem, int]) -> str:
    """상품과 수량으로 계산한 금액. 화면과 같은 형식이다. 예: $1,188.99"""
    total = sum(Decimal(str(product.price)) * quantity for product, quantity in lines)
    return f"${total:,.2f}"


@pytest.fixture
def cart_with(page: Page) -> Callable[..., CartPage]:
    """상품을 화면에서 담고 장바구니를 여는 함수."""

    def open_cart(*lines: tuple[ProductListItem, int]) -> CartPage:
        detail, header = ProductDetailPage(page), Header(page)
        in_cart = 0
        for product, quantity in lines:
            detail.open(product.id)
            detail.set_quantity(str(quantity))
            detail.add_to_cart()
            in_cart += quantity
            expect(header.cart_quantity).to_have_text(str(in_cart))
        header.open_cart()
        cart = CartPage(page)
        expect(cart.total).to_have_text(amount(*lines))
        return cart

    return open_cart


@allure.title("상품을 담으면 알림이 나오고 장바구니에 수량과 금액이 표시됨")
@pytest.mark.smoke
def test_adding_product_shows_notification_and_updates_cart(page: Page, products: list[ProductListItem]) -> None:
    product = products[0]
    detail, header, cart = ProductDetailPage(page), Header(page), CartPage(page)

    detail.open(product.id)
    detail.set_quantity("2")
    detail.add_to_cart()

    expect(detail.notification).to_have_text("Product added to shopping cart.")
    expect(header.cart_quantity).to_have_text("2")

    header.open_cart()
    expect(cart.names).to_have_text([product.name])
    expect(cart.quantity(product.name)).to_have_value("2")
    expect(cart.line_prices).to_have_text([amount((product, 2))])
    expect(cart.total).to_have_text(amount((product, 2)))


@allure.title("상세 화면은 잘못된 수량을 담을 수 있는 수량으로 고침 [{param_id}]")
@pytest.mark.parametrize(
    ("value", "corrected"),
    [
        pytest.param("0", "1", id="zero"),
        pytest.param("100", "99", id="over-max"),
        pytest.param("2.5", "2", id="decimal"),
    ],
)
def test_product_page_corrects_invalid_quantity(
    page: Page, products: list[ProductListItem], value: str, corrected: str
) -> None:
    detail = ProductDetailPage(page)
    detail.open(products[0].id)

    detail.set_quantity(value)
    expect(detail.quantity).to_have_value(corrected)

    detail.add_to_cart()
    expect(Header(page).cart_quantity).to_have_text(corrected)


@allure.title("품절 상품은 담기 버튼이 비활성화됨")
def test_out_of_stock_product_has_disabled_add_button(page: Page, api: ApiClient) -> None:
    listed = (p for p in get_all(api, "/products", ProductPage) if not p.in_stock)
    product = next((p for p in listed if not is_in_stock(api, p.id)), None)
    assert product, "품절 상품이 없음"
    detail = ProductDetailPage(page)

    detail.open(product.id)

    expect(detail.out_of_stock).to_have_text("Out of stock")
    expect(detail.add_button).to_be_disabled()


@allure.title("한 상품의 수량을 바꾸면 그 상품의 금액과 합계만 바뀌고 새로고침해도 유지됨")
def test_changing_quantity_updates_only_that_line_and_total(
    page: Page, cart_with: Callable[..., CartPage], products: list[ProductListItem]
) -> None:
    changed, other = products[:2]
    cart = cart_with((changed, 2), (other, 1))

    cart.set_quantity(changed.name, "4")

    for step in ("변경 직후", "새로고침 후"):
        with allure.step(step):
            if step == "새로고침 후":
                page.reload()
            expect(cart.names).to_have_text([changed.name, other.name])
            expect(cart.quantity(changed.name)).to_have_value("4")
            expect(cart.quantity(other.name)).to_have_value("1")
            expect(cart.line_prices).to_have_text([amount((changed, 4)), amount((other, 1))])
            expect(cart.total).to_have_text(amount((changed, 4), (other, 1)))
            expect(Header(page).cart_quantity).to_have_text("5")


@allure.title("장바구니에서 범위를 벗어난 수량은 1과 99 사이로 고쳐짐 [{param_id}]")
@pytest.mark.parametrize(
    ("value", "corrected"),
    [pytest.param("0", 1, id="zero"), pytest.param("100", MAX_QUANTITY, id="over-max")],
)
def test_cart_corrects_out_of_range_quantity(
    page: Page, cart_with: Callable[..., CartPage], products: list[ProductListItem], value: str, corrected: int
) -> None:
    product = products[0]
    cart = cart_with((product, 2))

    cart.set_quantity(product.name, value)

    expect(cart.quantity(product.name)).to_have_value(str(corrected))
    expect(cart.total).to_have_text(amount((product, corrected)))
    expect(Header(page).cart_quantity).to_have_text(str(corrected))


@allure.title("상품을 삭제하면 남은 상품만 계산되고 모두 삭제하면 빈 장바구니가 됨")
def test_removing_products_updates_total_until_cart_is_empty(
    page: Page, cart_with: Callable[..., CartPage], products: list[ProductListItem]
) -> None:
    removed, kept = products[:2]
    cart = cart_with((removed, 2), (kept, 1))

    cart.remove(removed.name)
    expect(cart.names).to_have_text([kept.name])
    expect(cart.total).to_have_text(amount((kept, 1)))
    expect(Header(page).cart_quantity).to_have_text("1")

    cart.remove(kept.name)
    expect(cart.empty_message).to_be_visible()
    expect(cart.names).to_have_count(0)
    expect(Header(page).cart_quantity).to_have_count(0)


@allure.title("친환경 상품이 절반을 넘으면 5% 할인되고, 절반이면 할인되지 않음")
def test_eco_discount_applies_only_when_more_than_half_are_eco_friendly(
    page: Page, api: ApiClient, products: list[ProductListItem]
) -> None:
    listed = (p for p in get_all(api, "/products", ProductPage) if p.in_stock and p.is_eco_friendly and not p.is_rental)
    eco = next((p for p in listed if is_in_stock(api, p.id)), None)
    assert eco, "살 수 있는 친환경 상품이 없음"
    regular = products[0]
    price = Decimal(str(eco.price))
    discounted = (price * Decimal("0.95")).quantize(Decimal("0.01"), ROUND_HALF_UP)
    detail, header, cart = ProductDetailPage(page), Header(page), CartPage(page)

    with allure.step("친환경 상품만 담음"):
        detail.open(eco.id)
        detail.add_to_cart()
        expect(header.cart_quantity).to_have_text("1")
        header.open_cart()
        expect(cart.eco_discount).to_be_visible()
        expect(cart.total).to_have_text(f"${discounted:,.2f}")

    with allure.step("일반 상품을 같은 수만큼 담음"):
        detail.open(regular.id)
        detail.add_to_cart()
        expect(header.cart_quantity).to_have_text("2")
        header.open_cart()
        expect(cart.total).to_have_text(amount((eco, 1), (regular, 1)))
        expect(cart.eco_discount).to_have_count(0)


@allure.title("로그인해도 담아 둔 상품이 유지됨")
def test_cart_is_kept_after_login(
    page: Page, cart_with: Callable[..., CartPage], products: list[ProductListItem], user: Account
) -> None:
    product = products[0]
    cart = cart_with((product, 3))

    login_page = LoginPage(page)
    login_page.open()
    login_page.login(user.email, user.password)
    expect(page).to_have_url("/account")

    Header(page).open_cart()
    expect(cart.names).to_have_text([product.name])
    expect(cart.quantity(product.name)).to_have_value("3")
    expect(cart.total).to_have_text(amount((product, 3)))


@allure.title("거부된 수량은 상품 금액에 반영되지 않음")
@known_bug("BUG-010")
def test_rejected_quantity_does_not_change_line_price(
    page: Page, cart_with: Callable[..., CartPage], products: list[ProductListItem]
) -> None:
    product = products[0]
    with precondition():
        cart = cart_with((product, 2))
        cart.set_quantity(product.name, "2.5")
        expect(page.get_by_role("alert").filter(has_text="The quantity field must be an integer.")).to_be_visible()
        # 저장된 수량은 그대로 2개다.
        expect(cart.total).to_have_text(amount((product, 2)))

    expect(cart.line_prices).to_have_text([amount((product, 2))])
