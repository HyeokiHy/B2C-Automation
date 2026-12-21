"""상품 목록 API: GET /products"""

import pytest
from playwright.sync_api import APIRequestContext

pytestmark = pytest.mark.api


def test_상품_목록_첫_페이지가_페이지_정보와_함께_반환됨(api: APIRequestContext) -> None:
    res = api.get("/products")

    assert res.status == 200
    assert res.headers["content-type"].startswith("application/json")

    body = res.json()
    # 페이지 단위로 나뉜 응답: 목록은 data에, 페이지 정보는 같은 단계의 다른 key에 있다.
    assert body["current_page"] == 1
    assert body["total"] > 0
    assert 0 < len(body["data"]) <= body["per_page"]
    # from~to는 이 페이지에 담긴 상품의 순번 범위다. 개수와 맞아야 한다.
    assert body["to"] - body["from"] + 1 == len(body["data"])
