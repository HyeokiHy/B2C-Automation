"""상품 API: GET /products, /products/{id}, /products/search

데모 데이터는 주기적으로 초기화되고 다른 사용자도 상품을 등록한다.
그래서 id와 개수를 고정값으로 쓰지 않고, 실행 시점의 응답에서 꺼내 비교한다.
"""

import allure
import pytest

from toolshop.api import ApiClient
from toolshop.products import ProductPage, get_all, get_page
from toolshop.schemas import Brand, ErrorResponse, Page, ProductDetail, ProductSearchItem

pytestmark = [pytest.mark.api, allure.feature("상품")]

SearchPage = Page[ProductSearchItem]


@allure.title("상품 목록 첫 페이지가 페이지 정보와 함께 반환됨")
def test_first_page_has_products_and_page_info(api: ApiClient) -> None:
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


@allure.title("둘째 페이지는 첫 페이지에 이어지는 다른 상품을 반환함")
def test_second_page_continues_from_first_page(api: ApiClient) -> None:
    first = get_page(api, "/products", ProductPage)
    second = get_page(api, "/products", ProductPage, page=2)

    assert second.current_page == 2
    assert first.to is not None
    assert second.from_ == first.to + 1
    assert {p.id for p in first.data}.isdisjoint({p.id for p in second.data})


@allure.title("마지막 페이지를 넘기면 200과 빈 목록을 반환함")
def test_page_beyond_last_returns_empty_list(api: ApiClient) -> None:
    beyond = get_page(api, "/products", ProductPage).last_page + 100

    page = get_page(api, "/products", ProductPage, page=beyond)

    assert page.current_page == beyond
    assert page.data == []
    assert page.from_ is None
    assert page.to is None
    assert page.total > 0  # 전체 개수는 그대로 알려 준다


@allure.title("상품 상세의 값이 목록의 값과 일치함")
def test_product_detail_matches_list(api: ApiClient) -> None:
    listed = get_page(api, "/products", ProductPage).data[0]

    res = api.get(f"/products/{listed.id}")

    assert res.status == 200, res.text()
    detail = ProductDetail.model_validate(res.json())
    # 상세에만 있는 필드를 빼면 목록 항목과 같아야 한다.
    common = detail.model_dump(exclude={"specs": True, "category": {"parent_id"}})
    assert common == listed.model_dump()
    assert all(spec.product_id == listed.id for spec in detail.specs)


@allure.title("없는 상품 id는 404와 오류 메시지를 반환함")
def test_unknown_product_id_returns_404(api: ApiClient) -> None:
    res = api.get("/products/does-not-exist")

    assert res.status == 404
    assert ErrorResponse.model_validate(res.json()).message == "Requested item not found"


@allure.title("브랜드로 거르면 그 브랜드의 상품만 빠짐없이 반환됨")
def test_brand_filter_returns_all_products_of_brand(api: ApiClient) -> None:
    res = api.get("/brands")
    assert res.status == 200, res.text()
    products = get_all(api, "/products", ProductPage)
    # 다른 사용자가 상품이 없는 브랜드를 추가할 수 있어, 상품이 있는 브랜드를 고른다.
    brands = [Brand.model_validate(item) for item in res.json()]
    brand = next((b for b in brands if any(p.brand.id == b.id for p in products)), None)
    assert brand, "상품이 있는 브랜드가 없음"
    expected = {p.id for p in products if p.brand.id == brand.id}

    filtered = get_all(api, "/products", ProductPage, by_brand=brand.id)

    assert {p.id for p in filtered} == expected


@allure.title("없는 브랜드로 거르면 빈 목록을 반환함")
def test_unknown_brand_filter_returns_empty_list(api: ApiClient) -> None:
    page = get_page(api, "/products", ProductPage, by_brand="does-not-exist")

    assert page.data == []
    assert page.total == 0


@allure.title("검색하면 이름에 검색어가 든 상품을 대소문자 구분 없이 모두 찾음 [{param_id}]")
@pytest.mark.parametrize("keyword", ["pliers", "PLIERS"], ids=["lowercase", "uppercase"])
def test_search_finds_all_matching_names_ignoring_case(api: ApiClient, keyword: str) -> None:
    expected = {p.id for p in get_all(api, "/products", ProductPage) if keyword.lower() in p.name.lower().split()}
    assert expected, f"비교할 상품이 없음: {keyword}"

    found = get_all(api, "/products/search", SearchPage, q=keyword)

    assert {p.id for p in found} == expected


@allure.title("일치하는 상품이 없는 검색어는 빈 목록을 반환함")
def test_search_without_match_returns_empty_list(api: ApiClient) -> None:
    page = get_page(api, "/products/search", SearchPage, q="zzzznotfound")

    assert page.data == []
    assert page.total == 0
