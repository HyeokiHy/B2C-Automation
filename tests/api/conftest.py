"""API 테스트가 함께 쓰는 fixture."""

from collections.abc import Iterator

import pytest
from playwright.sync_api import APIRequestContext

from toolshop.carts import create_cart
from toolshop.schemas import Page, ProductListItem


@pytest.fixture
def cart_id(api: APIRequestContext) -> Iterator[str]:
    """이 테스트만 쓰는 빈 장바구니."""
    cart_id = create_cart(api)
    yield cart_id
    api.delete(f"/carts/{cart_id}")


@pytest.fixture
def products(api: APIRequestContext) -> list[ProductListItem]:
    """첫 페이지에서 바로 살 수 있는 상품들 (품절과 대여 상품 제외)."""
    res = api.get("/products")
    assert res.status == 200, res.text()
    page = Page[ProductListItem].model_validate(res.json())
    available = [p for p in page.data if p.in_stock and not p.is_rental]
    assert len(available) >= 2, "테스트에 쓸 상품이 부족함"
    return available
