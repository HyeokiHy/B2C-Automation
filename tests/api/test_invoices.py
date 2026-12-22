"""주문(송장) API: POST /invoices, GET /invoices, /invoices/{id}

주문한 계정은 관리자도 삭제할 수 없다(409). 남는 계정을 줄이려고 주문은 모두 customer 계정 하나로 한다.
그래서 송장 목록을 확인할 때는 개수가 아니라 방금 만든 주문이 있는지를 본다.
"""

from dataclasses import dataclass
from decimal import Decimal

import allure
import pytest
from playwright.sync_api import APIResponse

from toolshop.api import ApiClient
from toolshop.carts import add_item
from toolshop.schemas import (
    CreatedInvoice,
    ErrorResponse,
    InvoiceDetail,
    InvoiceListItem,
    Page,
    PostalAddress,
    ProductListItem,
)
from toolshop.users import Account, bearer, get_token, register

pytestmark = [pytest.mark.api, allure.feature("주문")]


@pytest.fixture(scope="module")
def customer(api: ApiClient) -> Account:
    """주문하는 계정. 삭제할 수 없어 데모 데이터가 초기화될 때까지 남는다."""
    return register(api)


@pytest.fixture(scope="module")
def billing(api: ApiClient) -> dict[str, str]:
    """주문에 쓸 주소. 실제 주소라도 우편번호 조회 결과와 다르면 거부되어, 조회한 값을 쓴다."""
    res = api.get("/postcode-lookup", params={"country": "NL", "postcode": "1234AB", "house_number": "1"})
    assert res.status == 200, res.text()
    address = PostalAddress.model_validate(res.json())
    return {
        "billing_street": address.street,
        "billing_city": address.city,
        "billing_state": address.state,
        "billing_country": address.country,
        "billing_postal_code": address.postcode,
    }


def place_order(api: ApiClient, token: str, cart_id: str, billing: dict[str, str], **overrides: object) -> APIResponse:
    data = billing | {"payment_method": "cash-on-delivery", "payment_details": {}, "cart_id": cart_id} | overrides
    return api.post("/invoices", headers=bearer(token), data=data)


def to_cents(amount: float) -> Decimal:
    return Decimal(str(amount)).quantize(Decimal("0.01"))


@dataclass(frozen=True)
class Order:
    invoice: CreatedInvoice
    lines: dict[str, tuple[int, float]]  # 상품 id → (수량, 단가)
    total: Decimal


@pytest.fixture
def order(
    api: ApiClient, customer: Account, billing: dict[str, str], cart_id: str, products: list[ProductListItem]
) -> Order:
    """상품 2종을 담아 완료한 주문."""
    bought = [(products[0], 2), (products[1], 1)]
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


def test_주문하면_금액과_주소가_맞는_송장이_만들어져_목록과_상세에서_조회됨(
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


def test_다른_사용자의_송장은_조회할_수_없음(api: ApiClient, order: Order, user: Account) -> None:
    headers = bearer(get_token(api, user))

    res = api.get(f"/invoices/{order.invoice.id}", headers=headers)

    # 권한 없음(403)이 아니라 없는 송장과 같은 응답이라, 송장이 존재하는지도 드러나지 않는다.
    assert res.status == 404
    assert ErrorResponse.model_validate(res.json()).message == "Requested item not found"
    assert Page[InvoiceListItem].model_validate(api.get("/invoices", headers=headers).json()).total == 0


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_로그인하지_않으면_송장을_조회하거나_만들_수_없음(api: ApiClient, method: str) -> None:
    res = api.fetch(method, "/invoices")

    assert res.status == 401
    assert ErrorResponse.model_validate(res.json()).message == "Unauthorized"


def test_필수_항목이_없으면_주문이_거부되고_항목별_오류를_반환함(api: ApiClient, user: Account) -> None:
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


def test_지원하지_않는_결제_수단은_거부됨(
    api: ApiClient, user: Account, billing: dict[str, str], cart_id: str, products: list[ProductListItem]
) -> None:
    add_item(api, cart_id, products[0].id, 1)

    res = place_order(api, get_token(api, user), cart_id, billing, payment_method="does-not-exist")

    assert res.status == 422
    assert res.json() == {"payment_method": ["The selected payment method is invalid."]}


def test_없는_장바구니로는_주문할_수_없음(api: ApiClient, customer: Account, billing: dict[str, str]) -> None:
    res = place_order(api, get_token(api, customer), "does-not-exist", billing)

    assert res.status == 404
    assert ErrorResponse.model_validate(res.json()).message == "Requested item not found"


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-005: 거부된 주문이 금액 없는 송장을 남김")
def test_거부된_주문은_송장을_남기지_않음(api: ApiClient, customer: Account, billing: dict[str, str]) -> None:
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


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-004: 빈 장바구니로 주문하면 0원 송장이 만들어짐")
def test_빈_장바구니로는_주문할_수_없음(
    api: ApiClient, customer: Account, billing: dict[str, str], cart_id: str
) -> None:
    res = place_order(api, get_token(api, customer), cart_id, billing)

    if res.status >= 500:
        pytest.fail(f"예상하지 못한 응답: {res.status} {res.text()}")
    assert 400 <= res.status < 500


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-009: 주문 응답의 금액이 반올림되지 않음")
def test_주문_응답의_금액이_조회한_송장의_금액과_같음(
    api: ApiClient, customer: Account, billing: dict[str, str], cart_id: str, products: list[ProductListItem]
) -> None:
    # 실수 계산의 오차는 특정 수량에서만 드러난다. 주문하면 재고가 줄어들므로 오차가 생기는 가장 적은 수량을 쓴다.
    quantity, product = min(
        ((q, p) for p in products for q in range(2, 100) if Decimal(str(p.price * q)) != Decimal(str(p.price)) * q),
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
