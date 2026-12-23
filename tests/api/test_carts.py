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


@allure.title("새 장바구니는 비어 있음")
def test_new_cart_is_empty(api: ApiClient, cart_id: str) -> None:
    cart = get_cart(api, cart_id)

    assert cart.id == cart_id
    assert cart.cart_items == []


@allure.title("상품을 담으면 상품 정보와 수량이 장바구니에 표시됨")
def test_added_product_appears_in_cart(api: ApiClient, cart_id: str, products: list[ProductListItem]) -> None:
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


@allure.title("같은 상품을 다시 담으면 수량이 더해지고 다른 상품은 따로 담김")
def test_adding_same_product_increases_quantity(api: ApiClient, cart_id: str, products: list[ProductListItem]) -> None:
    first, second = products[:2]
    for product, quantity in [(first, 2), (first, 3), (second, 1)]:
        assert add_item(api, cart_id, product.id, quantity).status == 200

    assert quantities(api, cart_id) == {first.id: 5, second.id: 1}


@allure.title("수량을 변경하면 더해지지 않고 그 값으로 바뀜 [{param_id}]")
@pytest.mark.parametrize("quantity", [1, MAX_QUANTITY])
def test_updating_quantity_replaces_value(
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


@allure.title("잘못된 수량은 거부되고 장바구니는 그대로임 [{param_id}]")
@pytest.mark.parametrize("request_quantity", [add_item, set_quantity], ids=["add", "change"])
@pytest.mark.parametrize(("quantity", "message"), INVALID_QUANTITIES)
def test_invalid_quantity_is_rejected_and_cart_is_unchanged(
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


@allure.title("나눠 담아도 최대 수량을 넘을 수 없음")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-002: 나눠 담으면 최대 수량 99를 넘길 수 있음")
def test_adding_repeatedly_cannot_exceed_max_quantity(
    api: ApiClient, cart_id: str, products: list[ProductListItem]
) -> None:
    product = products[0]
    for _ in range(2):
        res = add_item(api, cart_id, product.id, 60)
        if res.status not in (200, 422):
            pytest.fail(f"예상하지 못한 응답: {res.status} {res.text()}")

    assert quantities(api, cart_id)[product.id] <= MAX_QUANTITY


@allure.title("품절 상품은 담을 수 없음")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-003: 품절 상품이 장바구니에 담김")
def test_out_of_stock_product_cannot_be_added(api: ApiClient, cart_id: str) -> None:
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


@allure.title("없는 상품은 담을 수 없음")
def test_unknown_product_cannot_be_added(api: ApiClient, cart_id: str) -> None:
    res = add_item(api, cart_id, "does-not-exist", 1)

    assert res.status == 422
    errors = ValidationErrorResponse.model_validate(res.json()).errors
    assert errors == {"product_id": ["The selected product id is invalid."]}


@allure.title("상품을 빼면 그 상품만 없어짐")
def test_removing_product_keeps_other_products(api: ApiClient, cart_id: str, products: list[ProductListItem]) -> None:
    removed, kept = products[:2]
    add_item(api, cart_id, removed.id, 1)
    add_item(api, cart_id, kept.id, 2)

    assert api.delete(f"/carts/{cart_id}/product/{removed.id}").status == 204

    assert quantities(api, cart_id) == {kept.id: 2}


@allure.title("장바구니를 삭제하면 조회할 수 없음")
def test_deleted_cart_cannot_be_fetched(api: ApiClient, cart_id: str) -> None:
    assert api.delete(f"/carts/{cart_id}").status == 204

    res = api.get(f"/carts/{cart_id}")

    assert res.status == 404
    assert ErrorResponse.model_validate(res.json()).message == "Requested item not found"
