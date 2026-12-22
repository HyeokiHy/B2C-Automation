"""장바구니 API: /carts, /carts/{id}, /carts/{id}/product/..."""

from collections.abc import Callable

import allure
import pytest
from playwright.sync_api import APIResponse

from toolshop.api import ApiClient
from toolshop.carts import add_item, get_cart, quantities, set_quantity
from toolshop.schemas import ErrorResponse, Page, ProductListItem, ResultResponse, ValidationErrorResponse

pytestmark = [pytest.mark.api, allure.feature("장바구니")]

MAX_QUANTITY = 99


def test_새_장바구니는_비어_있음(api: ApiClient, cart_id: str) -> None:
    cart = get_cart(api, cart_id)

    assert cart.id == cart_id
    assert cart.cart_items == []


def test_상품을_담으면_상품_정보와_수량이_장바구니에_표시됨(
    api: ApiClient, cart_id: str, products: list[ProductListItem]
) -> None:
    product = products[0]

    res = add_item(api, cart_id, product.id, 2)

    assert res.status == 200
    assert ResultResponse.model_validate(res.json()).result == "item added or updated"
    [item] = get_cart(api, cart_id).cart_items
    assert (item.cart_id, item.product_id, item.quantity) == (cart_id, product.id, 2)
    # 장바구니의 상품 정보는 상품 목록에서 이미지, 브랜드, 카테고리를 뺀 것과 같다.
    # 재고는 비교하지 않는다. 장바구니는 현재 값을, 목록은 최대 5분 전의 값을 보여 준다.
    not_compared = {"product_image", "brand", "category", "in_stock"}
    assert item.product.model_dump(exclude={"in_stock"}) == product.model_dump(exclude=not_compared)


def test_같은_상품을_다시_담으면_수량이_더해지고_다른_상품은_따로_담김(
    api: ApiClient, cart_id: str, products: list[ProductListItem]
) -> None:
    first, second = products[:2]
    for product, quantity in [(first, 2), (first, 3), (second, 1)]:
        assert add_item(api, cart_id, product.id, quantity).status == 200

    assert quantities(api, cart_id) == {first.id: 5, second.id: 1}


@pytest.mark.parametrize("quantity", [1, MAX_QUANTITY])
def test_수량을_변경하면_더해지지_않고_그_값으로_바뀜(
    api: ApiClient, cart_id: str, products: list[ProductListItem], quantity: int
) -> None:
    product = products[0]
    add_item(api, cart_id, product.id, 5)

    assert set_quantity(api, cart_id, product.id, quantity).status == 200

    assert quantities(api, cart_id) == {product.id: quantity}


INVALID_QUANTITIES = [
    pytest.param(0, "The quantity field must be at least 1.", id="zero"),
    pytest.param(-1, "The quantity field must be at least 1.", id="negative"),
    pytest.param(MAX_QUANTITY + 1, "The quantity field must not be greater than 99.", id="over-max"),
    pytest.param(1.5, "The quantity field must be an integer.", id="decimal"),
    pytest.param("x", "The quantity field must be an integer.", id="text"),
    pytest.param(None, "The quantity field is required.", id="null"),
]


@pytest.mark.parametrize("request_quantity", [add_item, set_quantity], ids=["add", "change"])
@pytest.mark.parametrize(("quantity", "message"), INVALID_QUANTITIES)
def test_잘못된_수량은_거부되고_장바구니는_그대로임(
    api: ApiClient,
    cart_id: str,
    products: list[ProductListItem],
    request_quantity: Callable[..., APIResponse],
    quantity: object,
    message: str,
) -> None:
    product = products[0]
    add_item(api, cart_id, product.id, 2)

    res = request_quantity(api, cart_id, product.id, quantity)

    assert res.status == 422
    assert ValidationErrorResponse.model_validate(res.json()).errors == {"quantity": [message]}
    assert quantities(api, cart_id) == {product.id: 2}


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-002: 나눠 담으면 최대 수량 99를 넘길 수 있음")
def test_나눠_담아도_최대_수량을_넘을_수_없음(api: ApiClient, cart_id: str, products: list[ProductListItem]) -> None:
    product = products[0]
    for _ in range(2):
        res = add_item(api, cart_id, product.id, 60)
        if res.status not in (200, 422):
            pytest.fail(f"예상하지 못한 응답: {res.status} {res.text()}")

    assert quantities(api, cart_id)[product.id] <= MAX_QUANTITY


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-003: 품절 상품이 장바구니에 담김")
def test_품절_상품은_담을_수_없음(api: ApiClient, cart_id: str) -> None:
    out_of_stock = None
    page_number, last_page = 1, 1
    while out_of_stock is None and page_number <= last_page:
        res = api.get("/products", params={"page": page_number})
        page = Page[ProductListItem].model_validate(res.json())
        out_of_stock = next((p for p in page.data if not p.in_stock and not p.is_rental), None)
        page_number, last_page = page_number + 1, page.last_page
    if out_of_stock is None:
        pytest.skip("품절 상품이 없음")

    res = add_item(api, cart_id, out_of_stock.id, 1)

    if res.status >= 500:
        pytest.fail(f"예상하지 못한 응답: {res.status} {res.text()}")
    assert 400 <= res.status < 500


def test_없는_상품은_담을_수_없음(api: ApiClient, cart_id: str) -> None:
    res = add_item(api, cart_id, "does-not-exist", 1)

    assert res.status == 422
    errors = ValidationErrorResponse.model_validate(res.json()).errors
    assert errors == {"product_id": ["The selected product id is invalid."]}


def test_상품을_빼면_그_상품만_없어짐(api: ApiClient, cart_id: str, products: list[ProductListItem]) -> None:
    removed, kept = products[:2]
    add_item(api, cart_id, removed.id, 1)
    add_item(api, cart_id, kept.id, 2)

    assert api.delete(f"/carts/{cart_id}/product/{removed.id}").status == 204

    assert quantities(api, cart_id) == {kept.id: 2}


def test_장바구니를_삭제하면_조회할_수_없음(api: ApiClient, cart_id: str) -> None:
    assert api.delete(f"/carts/{cart_id}").status == 204

    res = api.get(f"/carts/{cart_id}")

    assert res.status == 404
    assert ErrorResponse.model_validate(res.json()).message == "Requested item not found"
