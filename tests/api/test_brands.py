"""브랜드 API: GET /brands, /brands/{id}"""

import allure
import pytest

from toolshop.api import ApiClient
from toolshop.schemas import Brand, ErrorResponse

pytestmark = [pytest.mark.api, allure.feature("브랜드")]


def get_brands(api: ApiClient) -> list[Brand]:
    res = api.get("/brands")
    assert res.status == 200, res.text()
    return [Brand.model_validate(item) for item in res.json()]


@allure.title("브랜드 목록이 중복 없이 반환됨")
def test_brand_list_has_no_duplicates(api: ApiClient) -> None:
    brands = get_brands(api)

    assert brands
    assert len({b.id for b in brands}) == len(brands)


@allure.title("브랜드 상세의 값이 목록의 값과 일치함")
def test_brand_detail_matches_list(api: ApiClient) -> None:
    listed = get_brands(api)[0]

    res = api.get(f"/brands/{listed.id}")

    assert res.status == 200, res.text()
    assert Brand.model_validate(res.json()) == listed


@allure.title("없는 브랜드 id는 404와 오류 메시지를 반환함")
def test_unknown_brand_id_returns_404(api: ApiClient) -> None:
    res = api.get("/brands/does-not-exist")

    assert res.status == 404
    assert ErrorResponse.model_validate(res.json()).message == "Requested item not found"
