"""브랜드 API: GET /brands, /brands/{id}"""

import pytest
from playwright.sync_api import APIRequestContext

from toolshop.schemas import Brand, ErrorResponse

pytestmark = pytest.mark.api


def get_brands(api: APIRequestContext) -> list[Brand]:
    res = api.get("/brands")
    assert res.status == 200, res.text()
    return [Brand.model_validate(item) for item in res.json()]


def test_브랜드_목록이_중복_없이_반환됨(api: APIRequestContext) -> None:
    brands = get_brands(api)

    assert brands
    assert len({b.id for b in brands}) == len(brands)


def test_브랜드_상세의_값이_목록의_값과_일치함(api: APIRequestContext) -> None:
    listed = get_brands(api)[0]

    res = api.get(f"/brands/{listed.id}")

    assert res.status == 200, res.text()
    assert Brand.model_validate(res.json()) == listed


def test_없는_브랜드_id는_404와_오류_메시지를_반환함(api: APIRequestContext) -> None:
    res = api.get("/brands/does-not-exist")

    assert res.status == 404
    assert ErrorResponse.model_validate(res.json()).message == "Requested item not found"
