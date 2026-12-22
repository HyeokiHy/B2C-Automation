"""장바구니 API 호출. 로그인하지 않아도 쓸 수 있다."""

from playwright.sync_api import APIRequestContext, APIResponse

from toolshop.schemas import Cart


def create_cart(api: APIRequestContext) -> str:
    """빈 장바구니를 만들고 id를 반환한다."""
    res = api.post("/carts")
    if res.status != 201:
        raise RuntimeError(f"장바구니 생성 실패: {res.status} {res.text()}")
    cart_id = res.json()["id"]
    assert isinstance(cart_id, str)
    return cart_id


def add_item(api: APIRequestContext, cart_id: str, product_id: str, quantity: object) -> APIResponse:
    return api.post(f"/carts/{cart_id}", data={"product_id": product_id, "quantity": quantity})


def set_quantity(api: APIRequestContext, cart_id: str, product_id: str, quantity: object) -> APIResponse:
    return api.put(f"/carts/{cart_id}/product/quantity", data={"product_id": product_id, "quantity": quantity})


def get_cart(api: APIRequestContext, cart_id: str) -> Cart:
    res = api.get(f"/carts/{cart_id}")
    if res.status != 200:
        raise RuntimeError(f"장바구니 조회 실패: {res.status} {res.text()}")
    return Cart.model_validate(res.json())


def quantities(api: APIRequestContext, cart_id: str) -> dict[str, int]:
    """장바구니에 담긴 상품 id별 수량. 같은 상품이 두 줄로 나뉘어 있으면 실패한다."""
    items = get_cart(api, cart_id).cart_items
    result = {item.product_id: item.quantity for item in items}
    assert len(result) == len(items), "같은 상품이 여러 줄로 담겨 있음"
    return result
