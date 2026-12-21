"""상품 API: GET /products, /products/{id}, /products/search

데모 데이터는 주기적으로 초기화되고 다른 사용자도 상품을 등록한다.
그래서 id와 개수를 고정값으로 쓰지 않고, 실행 시점의 응답에서 꺼내 비교한다.
"""

import pytest
from playwright.sync_api import APIRequestContext

from toolshop.schemas import Brand, ErrorResponse, Page, ProductBase, ProductDetail, ProductListItem, ProductSearchItem

pytestmark = pytest.mark.api

ProductPage = Page[ProductListItem]
SearchPage = Page[ProductSearchItem]


def get_page[T: ProductBase](api: APIRequestContext, path: str, schema: type[Page[T]], **params: str | int) -> Page[T]:
    res = api.get(path, params={**params})
    assert res.status == 200, res.text()
    return schema.model_validate(res.json())


def get_all[T: ProductBase](api: APIRequestContext, path: str, schema: type[Page[T]], **params: str | int) -> list[T]:
    """마지막 페이지까지 모두 모은 목록."""
    first = get_page(api, path, schema, **params)
    items = first.data
    for number in range(2, first.last_page + 1):
        items += get_page(api, path, schema, **params, page=number).data
    return items


def test_상품_목록_첫_페이지가_페이지_정보와_함께_반환됨(api: APIRequestContext) -> None:
    res = api.get("/products")

    assert res.status == 200
    assert res.headers["content-type"].startswith("application/json")

    page = ProductPage.model_validate(res.json())
    assert page.current_page == 1
    assert page.total > 0
    assert 0 < len(page.data) <= page.per_page
    # from~to는 이 페이지에 담긴 상품의 순번 범위다. 개수와 맞아야 한다.
    assert page.from_ == 1
    assert page.to == len(page.data)


def test_둘째_페이지는_첫_페이지에_이어지는_다른_상품을_반환함(api: APIRequestContext) -> None:
    first = get_page(api, "/products", ProductPage)
    second = get_page(api, "/products", ProductPage, page=2)

    assert second.current_page == 2
    assert first.to is not None
    assert second.from_ == first.to + 1
    assert {p.id for p in first.data}.isdisjoint({p.id for p in second.data})


def test_마지막_페이지를_넘기면_200과_빈_목록을_반환함(api: APIRequestContext) -> None:
    beyond = get_page(api, "/products", ProductPage).last_page + 100

    page = get_page(api, "/products", ProductPage, page=beyond)

    assert page.current_page == beyond
    assert page.data == []
    assert page.from_ is None
    assert page.to is None
    assert page.total > 0  # 전체 개수는 그대로 알려 준다


def test_상품_상세의_값이_목록의_값과_일치함(api: APIRequestContext) -> None:
    listed = get_page(api, "/products", ProductPage).data[0]

    res = api.get(f"/products/{listed.id}")

    assert res.status == 200, res.text()
    detail = ProductDetail.model_validate(res.json())
    # 상세에만 있는 필드를 빼면 목록 항목과 같아야 한다.
    common = detail.model_dump(exclude={"specs": True, "category": {"parent_id"}})
    assert common == listed.model_dump()
    assert all(spec.product_id == listed.id for spec in detail.specs)


def test_없는_상품_id는_404와_오류_메시지를_반환함(api: APIRequestContext) -> None:
    res = api.get("/products/does-not-exist")

    assert res.status == 404
    assert ErrorResponse.model_validate(res.json()).message == "Requested item not found"


def test_브랜드로_거르면_그_브랜드의_상품만_빠짐없이_반환됨(api: APIRequestContext) -> None:
    res = api.get("/brands")
    assert res.status == 200, res.text()
    brand = Brand.model_validate(res.json()[0])
    expected = {p.id for p in get_all(api, "/products", ProductPage) if p.brand.id == brand.id}
    assert expected, f"비교할 상품이 없음: {brand.name}"

    filtered = get_all(api, "/products", ProductPage, by_brand=brand.id)

    assert {p.id for p in filtered} == expected


def test_없는_브랜드로_거르면_빈_목록을_반환함(api: APIRequestContext) -> None:
    page = get_page(api, "/products", ProductPage, by_brand="does-not-exist")

    assert page.data == []
    assert page.total == 0


@pytest.mark.parametrize("keyword", ["pliers", "PLIERS"], ids=["lowercase", "uppercase"])
def test_검색하면_이름에_검색어가_든_상품을_대소문자_구분_없이_모두_찾음(api: APIRequestContext, keyword: str) -> None:
    expected = {p.id for p in get_all(api, "/products", ProductPage) if keyword.lower() in p.name.lower().split()}
    assert expected, f"비교할 상품이 없음: {keyword}"

    found = get_all(api, "/products/search", SearchPage, q=keyword)

    assert {p.id for p in found} == expected


def test_일치하는_상품이_없는_검색어는_빈_목록을_반환함(api: APIRequestContext) -> None:
    page = get_page(api, "/products/search", SearchPage, q="zzzznotfound")

    assert page.data == []
    assert page.total == 0
