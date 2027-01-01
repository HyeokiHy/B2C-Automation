"""주문(송장) API: POST /invoices, GET /invoices, /invoices/{id}

주문한 계정은 관리자도 삭제할 수 없다(409). 남는 계정을 줄이려고 주문은 모두 customer 계정 하나로 한다.
그래서 송장 목록을 확인할 때는 개수가 아니라 방금 만든 주문이 있는지를 본다.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

import allure
import pytest

from tests.known_bugs import known_bug
from toolshop.api import ApiClient
from toolshop.carts import add_item
from toolshop.invoices import place_order
from toolshop.products import ProductPage, get_all, get_page, is_in_stock
from toolshop.schemas import (
    CreatedInvoice,
    ErrorResponse,
    InvoiceDetail,
    InvoiceListItem,
    Page,
    ProductListItem,
)
from toolshop.users import Account, bearer, get_token

pytestmark = [pytest.mark.api, allure.feature("주문")]


def to_cents(amount: float | Decimal) -> Decimal:
    return Decimal(str(amount)).quantize(Decimal("0.01"), ROUND_HALF_UP)


@dataclass(frozen=True)
class Order:
    invoice: CreatedInvoice
    lines: dict[str, tuple[int, float]]  # 상품 id → (수량, 단가)
    total: Decimal


@pytest.fixture
def order(
    api: ApiClient, customer: Account, billing: dict[str, str], cart_id: str, products_to_order: list[ProductListItem]
) -> Order:
    """상품 2종을 담아 완료한 주문."""
    bought = [(products_to_order[0], 2), (products_to_order[1], 1)]
    for product, quantity in bought:
        assert add_item(api, cart_id, product.id, quantity).status == 200
    res = place_order(api, get_token(api, customer), cart_id, billing)
    assert res.status == 201, res.text()
    return Order(
        invoice=CreatedInvoice.model_validate(res.json()),
        lines={p.id: (quantity, p.price) for p, quantity in bought},
        # 실수로 더하면 오차가 생기므로 금액은 Decimal로 계산한다.
        total=sum((Decimal(str(p.price)) * quantity for p, quantity in bought), Decimal(0)),
    )


@allure.title("주문하면 금액과 주소가 맞는 송장이 만들어져 목록과 상세에서 조회됨")
def test_order_creates_invoice_with_correct_amount_and_address(
    api: ApiClient, customer: Account, billing: dict[str, str], order: Order
) -> None:
    created = order.invoice
    assert created.user_id == customer.id
    assert created.model_dump(include=set(billing)) == billing
    # 주문 직후의 응답은 센트 단위로 반올림되지 않은 값일 수 있다(BUG-009). 조회한 송장은 아래에서 정확히 비교한다.
    assert to_cents(created.subtotal) == to_cents(created.total) == order.total

    headers = bearer(get_token(api, customer))
    detail_res = api.get(f"/invoices/{created.id}", headers=headers)
    list_res = api.get("/invoices", headers=headers)

    assert detail_res.status == list_res.status == 200
    detail = InvoiceDetail.model_validate(detail_res.json())
    # 같은 계정에 다른 테스트가 남긴 비정상 송장(BUG-005)이 있을 수 있어, 이 주문만 골라 검증한다.
    [listed_raw] = [i for i in list_res.json()["data"] if i["id"] == created.id]
    listed = InvoiceListItem.model_validate(listed_raw)
    for invoice in (detail, listed):
        assert invoice.invoice_number == created.invoice_number
        assert invoice.status == "AWAITING_FULFILLMENT"
        assert invoice.payment.payment_method == "cash-on-delivery"
        assert invoice.model_dump(include=set(billing)) == billing
        assert Decimal(str(invoice.total)) == order.total
        assert {line.product_id: (line.quantity, line.unit_price) for line in invoice.invoicelines} == order.lines


@pytest.fixture
def discount_products(api: ApiClient, products_to_order: list[ProductListItem]) -> dict[str, ProductListItem]:
    """할인 조건을 만드는 상품: 친환경, 대여, 둘 다 아닌 일반 상품."""
    listed = [p for p in get_all(api, "/products", ProductPage) if p.in_stock and p.is_eco_friendly and not p.is_rental]
    # 주문하면 재고가 줄어든다. 장바구니 화면 테스트는 앞쪽 상품을 쓰므로 뒤에서부터 고른다.
    eco = next((p for p in reversed(listed) if is_in_stock(api, p.id)), None)
    # 대여 상품은 기본 목록에 나오지 않고, 살 수 있어도 재고가 없다고 나온다.
    rentals = get_page(api, "/products", ProductPage, is_rental="true").data
    rental = next((p for p in rentals if p.is_rental and not p.is_eco_friendly), None)
    assert eco, "살 수 있는 친환경 상품이 없음"
    assert rental, "친환경이 아닌 대여 상품이 없음"
    return {"eco": eco, "rental": rental, "regular": products_to_order[2]}


@allure.title("할인 조건에 맞는 주문만 할인된 금액으로 송장이 만들어짐 [{param_id}]")
@pytest.mark.parametrize(
    ("bought", "eco_percent", "rental_percent"),
    [
        pytest.param({"eco": 2, "regular": 1}, 5, 0, id="eco-over-half"),
        pytest.param({"eco": 1, "regular": 1}, 0, 0, id="eco-half"),
        pytest.param({"rental": 1, "regular": 1}, 0, 15, id="rental-and-regular"),
        pytest.param({"rental": 1}, 0, 0, id="rental-only"),
    ],
)
def test_order_total_reflects_discount(
    api: ApiClient,
    customer: Account,
    billing: dict[str, str],
    cart_id: str,
    discount_products: dict[str, ProductListItem],
    bought: dict[str, int],
    eco_percent: int,
    rental_percent: int,
) -> None:
    for kind, quantity in bought.items():
        assert add_item(api, cart_id, discount_products[kind].id, quantity).status == 200
    subtotal = sum((Decimal(str(discount_products[k].price)) * q for k, q in bought.items()), Decimal(0))
    eco_discount, rental_discount = subtotal * eco_percent / 100, subtotal * rental_percent / 100
    token = get_token(api, customer)

    res = place_order(api, token, cart_id, billing)

    assert res.status == 201, res.text()
    created = CreatedInvoice.model_validate(res.json())
    detail_res = api.get(f"/invoices/{created.id}", headers=bearer(token))
    assert detail_res.status == 200, detail_res.text()
    detail = InvoiceDetail.model_validate(detail_res.json())
    for invoice in (created, detail):
        assert (invoice.eco_discount_percentage, invoice.additional_discount_percentage or 0) == (
            eco_percent,
            rental_percent,
        )
        # 할인 금액은 반올림되지 않은 값일 수 있어(BUG-009, BUG-016) 센트 단위로 비교한다.
        assert to_cents(invoice.eco_discount_amount) == to_cents(eco_discount)
        assert to_cents(invoice.additional_discount_amount) == to_cents(rental_discount)
    # 주문 직후의 응답은 반올림되지 않는다(BUG-009). 최종 금액은 저장된 송장에서 정확히 비교한다.
    assert Decimal(str(detail.subtotal)) == subtotal
    assert Decimal(str(detail.total)) == to_cents(subtotal - eco_discount - rental_discount)


@allure.title("다른 사용자의 송장은 조회할 수 없음")
def test_other_users_invoice_is_not_accessible(api: ApiClient, order: Order, user: Account) -> None:
    headers = bearer(get_token(api, user))

    res = api.get(f"/invoices/{order.invoice.id}", headers=headers)

    # 권한 없음(403)이 아니라 없는 송장과 같은 응답이라, 송장이 존재하는지도 드러나지 않는다.
    assert res.status == 404
    assert ErrorResponse.model_validate(res.json()).message == "Requested item not found"
    assert Page[InvoiceListItem].model_validate(api.get("/invoices", headers=headers).json()).total == 0


@allure.title("로그인하지 않으면 송장을 조회하거나 만들 수 없음 [{param_id}]")
@pytest.mark.parametrize("method", ["GET", "POST"])
def test_invoices_require_login(api: ApiClient, method: str) -> None:
    res = api.fetch(method, "/invoices")

    assert res.status == 401
    assert ErrorResponse.model_validate(res.json()).message == "Unauthorized"


@allure.title("필수 항목이 없으면 주문이 거부되고 항목별 오류를 반환함")
def test_missing_required_fields_return_error_per_field(api: ApiClient, user: Account) -> None:
    res = api.post("/invoices", headers=bearer(get_token(api, user)), data={})

    assert res.status == 422
    assert res.json() == {
        "billing_street": ["The billing street field is required."],
        "billing_city": ["The billing city field is required."],
        "billing_country": ["The billing country field is required."],
        "payment_method": ["The payment method field is required."],
        "payment_details": ["The payment details field must be present."],
        "cart_id": ["The cart id field is required."],
    }


@allure.title("지원하지 않는 결제 수단은 거부됨")
def test_unsupported_payment_method_is_rejected(
    api: ApiClient, user: Account, billing: dict[str, str], cart_id: str, products: list[ProductListItem]
) -> None:
    add_item(api, cart_id, products[0].id, 1)

    res = place_order(api, get_token(api, user), cart_id, billing, payment_method="does-not-exist")

    assert res.status == 422
    assert res.json() == {"payment_method": ["The selected payment method is invalid."]}


@allure.title("없는 장바구니로는 주문할 수 없음")
def test_unknown_cart_cannot_be_ordered(api: ApiClient, customer: Account, billing: dict[str, str]) -> None:
    res = place_order(api, get_token(api, customer), "does-not-exist", billing)

    assert res.status == 404
    assert ErrorResponse.model_validate(res.json()).message == "Requested item not found"


@allure.title("거부된 주문은 송장을 남기지 않음")
@known_bug("BUG-005")
def test_rejected_order_leaves_no_invoice(api: ApiClient, customer: Account, billing: dict[str, str]) -> None:
    token = get_token(api, customer)

    def invoice_count() -> int:
        res = api.get("/invoices", headers=bearer(token))
        if res.status != 200:
            pytest.fail(f"송장 목록 조회 실패: {res.status} {res.text()}")
        return int(res.json()["total"])

    before = invoice_count()
    res = place_order(api, token, "does-not-exist", billing)
    if res.status != 404:
        pytest.fail(f"예상하지 못한 응답: {res.status} {res.text()}")

    assert invoice_count() == before


@allure.title("빈 장바구니로는 주문할 수 없음")
@known_bug("BUG-004")
def test_empty_cart_cannot_be_ordered(api: ApiClient, customer: Account, billing: dict[str, str], cart_id: str) -> None:
    res = place_order(api, get_token(api, customer), cart_id, billing)

    if res.status >= 500:
        pytest.fail(f"예상하지 못한 응답: {res.status} {res.text()}")
    assert 400 <= res.status < 500


@allure.title("주문 응답의 금액이 조회한 송장의 금액과 같음")
@known_bug("BUG-009")
def test_order_response_total_matches_fetched_invoice(
    api: ApiClient, customer: Account, billing: dict[str, str], cart_id: str, products_to_order: list[ProductListItem]
) -> None:
    # 실수 계산의 오차는 특정 수량에서만 드러난다. 주문하면 재고가 줄어들므로 오차가 생기는 가장 적은 수량을 쓴다.
    quantity, product = min(
        (
            (q, p)
            for p in products_to_order
            for q in range(2, 100)
            if Decimal(str(p.price * q)) != Decimal(str(p.price)) * q
        ),
        key=lambda candidate: candidate[0],
    )
    token = get_token(api, customer)
    if add_item(api, cart_id, product.id, quantity).status != 200:
        pytest.fail("준비 단계 실패: 장바구니에 담지 못함")

    res = place_order(api, token, cart_id, billing)
    if res.status != 201:
        pytest.fail(f"준비 단계 실패: 주문하지 못함 {res.status} {res.text()}")
    created = CreatedInvoice.model_validate(res.json())
    detail_res = api.get(f"/invoices/{created.id}", headers=bearer(token))
    if detail_res.status != 200:
        pytest.fail(f"준비 단계 실패: 송장을 조회하지 못함 {detail_res.status}")

    assert created.total == InvoiceDetail.model_validate(detail_res.json()).total


@allure.title("대여 할인 금액이 송장에 센트 단위로 저장됨")
@known_bug("BUG-016")
def test_rental_discount_is_stored_in_cents(
    api: ApiClient,
    customer: Account,
    billing: dict[str, str],
    cart_id: str,
    discount_products: dict[str, ProductListItem],
) -> None:
    rental, regular = discount_products["rental"], discount_products["regular"]
    # 15%가 센트로 나누어떨어지지 않아야 드러난다. 재고를 아끼려고 그런 수량 중 가장 적은 것을 쓴다.
    subtotals = ((q, Decimal(str(rental.price)) + Decimal(str(regular.price)) * q) for q in range(1, 21))
    quantity = next((q for q, subtotal in subtotals if subtotal * 15 % 1 != 0), None)
    if quantity is None:
        pytest.fail("준비 단계 실패: 할인 금액이 센트로 나누어떨어지지 않는 수량이 없음")
    token = get_token(api, customer)
    for product, count in ((rental, 1), (regular, quantity)):
        if add_item(api, cart_id, product.id, count).status != 200:
            pytest.fail("준비 단계 실패: 장바구니에 담지 못함")

    res = place_order(api, token, cart_id, billing)
    if res.status != 201:
        pytest.fail(f"준비 단계 실패: 주문하지 못함 {res.status} {res.text()}")
    detail_res = api.get(f"/invoices/{res.json()['id']}", headers=bearer(token))
    if detail_res.status != 200:
        pytest.fail(f"준비 단계 실패: 송장을 조회하지 못함 {detail_res.status}")
    detail = InvoiceDetail.model_validate(detail_res.json())
    if detail.additional_discount_percentage != 15:
        pytest.fail(f"준비 단계 실패: 할인율이 {detail.additional_discount_percentage}")

    discount = Decimal(str(detail.additional_discount_amount))
    assert discount == to_cents(discount)
