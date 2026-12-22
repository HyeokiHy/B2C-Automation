"""API 테스트가 함께 쓰는 fixture."""

from collections.abc import Iterator

import pytest

from toolshop.api import ApiClient
from toolshop.carts import create_cart


@pytest.fixture
def cart_id(api: ApiClient) -> Iterator[str]:
    """이 테스트만 쓰는 빈 장바구니."""
    cart_id = create_cart(api)
    yield cart_id
    api.delete(f"/carts/{cart_id}")
