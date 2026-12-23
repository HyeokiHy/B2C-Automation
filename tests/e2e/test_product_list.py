"""홈 화면의 상품 목록: 표시, 페이지 이동, 정렬, 필터, 검색

기댓값은 화면이 아니라 API로 받은 전체 상품에서 계산한다.
"""

from collections.abc import Callable

import allure
import pytest
from playwright.sync_api import Page, Route, expect

from tests.e2e.helpers import precondition
from toolshop.api import ApiClient
from toolshop.pages.home_page import HomePage
from toolshop.pages.product_page import ProductPage as ProductDetailPage
from toolshop.products import ProductPage, get_all, get_page
from toolshop.schemas import ProductListItem

pytestmark = [pytest.mark.e2e, allure.feature("상품 목록 화면")]

PER_PAGE = 9


@pytest.fixture(scope="module")
def catalog(api: ApiClient) -> list[ProductListItem]:
    """홈 화면에 나와야 하는 상품. 화면은 기본으로 대여 상품을 빼고 가격 범위 1~100을 적용한다."""
    products = get_all(api, "/products", ProductPage)
    return [p for p in products if not p.is_rental and 1 <= p.price <= 100]


@pytest.fixture
def home(page: Page) -> HomePage:
    home = HomePage(page)
    home.open()
    return home


def names(products: list[ProductListItem]) -> list[str]:
    return [p.name for p in products]


def prices(products: list[ProductListItem]) -> list[str]:
    return [f"${p.price:.2f}" for p in products]


@allure.title("첫 페이지에 상품의 이름과 가격이 표시됨")
def test_first_page_shows_product_names_and_prices(home: HomePage, catalog: list[ProductListItem]) -> None:
    first_page = catalog[:PER_PAGE]

    expect(home.names).to_have_text(names(first_page))
    expect(home.prices).to_have_text(prices(first_page))
    expect(home.active_page).to_have_text("1")


@allure.title("품절 상품에만 품절 표시가 있음")
def test_out_of_stock_label_appears_only_on_out_of_stock_products(api: ApiClient, home: HomePage) -> None:
    # 목록은 조회 조건마다 따로 캐시되어 재고가 잠시 다를 수 있다. 화면과 같은 조건으로 조회해 비교한다.
    first_page = get_page(api, "/products", ProductPage, page=1, between="price,1,100", is_rental="false").data
    expect(home.names).to_have_text(names(first_page))

    expect(home.names_of_out_of_stock()).to_have_text(names([p for p in first_page if not p.in_stock]))


@allure.title("페이지를 이동하면 이어지는 상품이 표시됨")
def test_changing_page_shows_next_products(home: HomePage, catalog: list[ProductListItem]) -> None:
    home.go_to_page(2)

    expect(home.names).to_have_text(names(catalog[PER_PAGE : PER_PAGE * 2]))
    expect(home.active_page).to_have_text("2")


@allure.title("마지막 페이지에서는 다음 버튼이 비활성화됨")
def test_next_button_is_disabled_on_last_page(home: HomePage, catalog: list[ProductListItem]) -> None:
    last_page = (len(catalog) - 1) // PER_PAGE + 1

    home.go_to_page(last_page)

    expect(home.names).to_have_text(names(catalog[(last_page - 1) * PER_PAGE :]))
    expect(home.next_page).to_contain_class("disabled")


@allure.title("가격으로 정렬하면 전체 상품이 가격 순서로 표시됨 [{param_id}]")
@pytest.mark.parametrize("reverse", [False, True], ids=["asc", "desc"])
def test_sort_by_price_orders_all_products(home: HomePage, catalog: list[ProductListItem], reverse: bool) -> None:
    home.sort_by("price,desc" if reverse else "price,asc")

    # 가격이 같은 상품끼리의 순서는 정해져 있지 않으므로 가격만 비교한다.
    expected = sorted(catalog, key=lambda p: p.price, reverse=reverse)
    expect(home.prices).to_have_text(prices(expected[:PER_PAGE]))


@allure.title("이름으로 정렬하면 전체 상품이 이름 순서로 표시됨 [{param_id}]")
@pytest.mark.parametrize("reverse", [False, True], ids=["asc", "desc"])
def test_sort_by_name_orders_all_products(home: HomePage, catalog: list[ProductListItem], reverse: bool) -> None:
    home.sort_by("name,desc" if reverse else "name,asc")

    expected = sorted(catalog, key=lambda p: p.name.lower(), reverse=reverse)
    expect(home.names).to_have_text(names(expected[:PER_PAGE]))


@allure.title("정렬한 목록에 필터를 선택하면 조건에 맞는 상품만 정렬된 채로 표시됨 [{param_id}]")
@pytest.mark.parametrize(
    ("label", "matches"),
    [
        pytest.param("Hammer", lambda p: p.category.name == "Hammer", id="category"),
        pytest.param("MightyCraft Hardware", lambda p: p.brand.name == "MightyCraft Hardware", id="brand"),
        pytest.param("Show only eco-friendly products", lambda p: p.is_eco_friendly, id="eco-friendly"),
    ],
)
def test_filter_on_sorted_list_keeps_sort_order(
    home: HomePage, catalog: list[ProductListItem], label: str, matches: Callable[[ProductListItem], bool]
) -> None:
    by_name = sorted(catalog, key=lambda p: p.name.lower())
    expected = [p for p in by_name if matches(p)]
    assert 0 < len(expected) < len(catalog), "필터의 효과를 확인할 수 없는 데이터"
    home.sort_by("name,asc")
    expect(home.names).to_have_text(names(by_name[:PER_PAGE]))

    home.filter_by(label)

    expect(home.names).to_have_text(names(expected[:PER_PAGE]))


@allure.title("검색하면 이름에 검색어가 든 상품과 검색어가 표시됨")
def test_search_shows_matching_products_and_search_term(home: HomePage, catalog: list[ProductListItem]) -> None:
    expected = [p for p in catalog if "pliers" in p.name.lower().split()]
    assert expected, "비교할 상품이 없음"

    home.search("pliers")

    expect(home.search_caption).to_have_text("Searched for: pliers")
    expect(home.names).to_have_text(names(expected))


@allure.title("검색 결과가 없으면 안내 문구가 표시됨")
def test_search_without_result_shows_message(home: HomePage) -> None:
    home.search("zzzznotfound")

    expect(home.no_results).to_have_text("There are no products found.")
    expect(home.names).to_have_count(0)


@allure.title("검색을 초기화하면 처음 목록으로 돌아감")
def test_clearing_search_restores_initial_list(home: HomePage, catalog: list[ProductListItem]) -> None:
    home.search("pliers")
    expect(home.search_caption).to_be_visible()

    home.reset_search()

    expect(home.names).to_have_text(names(catalog[:PER_PAGE]))
    expect(home.search_caption).to_have_count(0)


@allure.title("상품을 선택하면 상세 화면에 같은 상품이 표시됨")
def test_selecting_product_opens_its_detail_page(page: Page, home: HomePage, catalog: list[ProductListItem]) -> None:
    product = catalog[0]

    home.open_product(product.name)

    detail = ProductDetailPage(page)
    expect(page).to_have_url(f"/product/{product.id}")
    expect(detail.name).to_have_text(product.name)
    expect(detail.price).to_have_text(f"{product.price:.2f}")
    expect(detail.category).to_have_text(product.category.name)
    expect(detail.brand).to_have_text(product.brand.name)


@allure.title("다른 페이지에서 정렬하면 페이지 표시도 1로 돌아감")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-006: 정렬하면 목록은 1페이지인데 표시는 그대로임")
def test_sorting_from_another_page_resets_page_indicator(home: HomePage, catalog: list[ProductListItem]) -> None:
    with precondition():
        home.go_to_page(3)
        expect(home.active_page).to_have_text("3")
        home.sort_by("price,asc")
        # 목록은 정렬된 첫 페이지로 바뀐다.
        expect(home.prices).to_have_text(prices(sorted(catalog, key=lambda p: p.price)[:PER_PAGE]))

    expect(home.active_page).to_have_text("1")


@allure.title("정렬을 고른 뒤 검색하면 검색 결과도 정렬됨")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-007: 정렬을 고른 뒤 검색하면 정렬이 적용되지 않음")
def test_search_after_sorting_keeps_sort_order(home: HomePage, catalog: list[ProductListItem]) -> None:
    expected = sorted((p for p in catalog if "pliers" in p.name.lower().split()), key=lambda p: p.price)
    with precondition():
        assert prices(expected) != prices([p for p in catalog if p in expected]), "정렬 여부를 구분할 수 없는 데이터"
        home.sort_by("price,asc")
        expect(home.prices).to_have_text(prices(sorted(catalog, key=lambda p: p.price)[:PER_PAGE]))
        home.search("pliers")
        expect(home.search_caption).to_be_visible()
        expect(home.names).to_have_count(len(expected))
        expect(home.sort_select).to_have_value("price,asc")  # 화면에는 정렬이 선택된 채로 남아 있다

    expect(home.prices).to_have_text(prices(expected))


@allure.title("첫 목록이 늦게 도착해도 검색 결과가 유지됨")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-008: 늦게 온 이전 응답이 검색 결과를 덮어씀")
def test_late_initial_list_keeps_search_results(page: Page, catalog: list[ProductListItem]) -> None:
    expected = names([p for p in catalog if "pliers" in p.name.lower().split()])
    held: list[Route] = []
    home = HomePage(page)

    with precondition():
        # 첫 목록 요청을 붙잡아 두고, 그 사이에 검색을 끝낸다.
        page.route("**/products", held.append)
        home.load()
        home.search("pliers")
        expect(home.names).to_have_text(expected)
        assert len(held) == 1, f"붙잡은 요청이 {len(held)}개"

    with allure.step("붙잡아 둔 첫 목록 응답 도착"):
        with page.expect_response("**/products") as response:
            held[0].continue_()
        response.value.finished()
        # 응답이 화면에 반영될 때까지 화면을 두 번 그리게 한다.
        page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")

    expect(home.search_caption).to_have_text("Searched for: pliers")
    expect(home.names).to_have_text(expected)
