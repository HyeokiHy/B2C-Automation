"""홈 화면의 상품 목록: 표시, 페이지 이동, 정렬, 필터, 검색

기댓값은 화면이 아니라 API로 받은 전체 상품에서 계산한다.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager

import allure
import pytest
from playwright.sync_api import Page, Route, expect

from toolshop.api import ApiClient
from toolshop.pages.home_page import HomePage
from toolshop.pages.product_page import ProductPage as ProductDetailPage
from toolshop.products import ProductPage, get_all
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


@contextmanager
def precondition() -> Iterator[None]:
    """알려진 결함 테스트의 준비 단계. 여기서 실패하면 결함으로 보지 않고 실제 실패로 처리한다."""
    try:
        yield
    except AssertionError as e:
        pytest.fail(f"준비 단계 실패: {e}")


def test_첫_페이지에_상품의_이름과_가격이_표시됨(home: HomePage, catalog: list[ProductListItem]) -> None:
    first_page = catalog[:PER_PAGE]

    expect(home.names).to_have_text(names(first_page))
    expect(home.prices).to_have_text(prices(first_page))
    expect(home.active_page).to_have_text("1")


def test_품절_상품에만_품절_표시가_있음(home: HomePage, catalog: list[ProductListItem]) -> None:
    first_page = catalog[:PER_PAGE]
    expect(home.names).to_have_text(names(first_page))

    expect(home.names_of_out_of_stock()).to_have_text(names([p for p in first_page if not p.in_stock]))


def test_페이지를_이동하면_이어지는_상품이_표시됨(home: HomePage, catalog: list[ProductListItem]) -> None:
    home.go_to_page(2)

    expect(home.names).to_have_text(names(catalog[PER_PAGE : PER_PAGE * 2]))
    expect(home.active_page).to_have_text("2")


def test_마지막_페이지에서는_다음_버튼이_비활성화됨(home: HomePage, catalog: list[ProductListItem]) -> None:
    last_page = (len(catalog) - 1) // PER_PAGE + 1

    home.go_to_page(last_page)

    expect(home.names).to_have_text(names(catalog[(last_page - 1) * PER_PAGE :]))
    expect(home.next_page).to_contain_class("disabled")


@pytest.mark.parametrize("reverse", [False, True], ids=["asc", "desc"])
def test_가격으로_정렬하면_전체_상품이_가격_순서로_표시됨(
    home: HomePage, catalog: list[ProductListItem], reverse: bool
) -> None:
    home.sort_by("price,desc" if reverse else "price,asc")

    # 가격이 같은 상품끼리의 순서는 정해져 있지 않으므로 가격만 비교한다.
    expected = sorted(catalog, key=lambda p: p.price, reverse=reverse)
    expect(home.prices).to_have_text(prices(expected[:PER_PAGE]))


@pytest.mark.parametrize("reverse", [False, True], ids=["asc", "desc"])
def test_이름으로_정렬하면_전체_상품이_이름_순서로_표시됨(
    home: HomePage, catalog: list[ProductListItem], reverse: bool
) -> None:
    home.sort_by("name,desc" if reverse else "name,asc")

    expected = sorted(catalog, key=lambda p: p.name.lower(), reverse=reverse)
    expect(home.names).to_have_text(names(expected[:PER_PAGE]))


@pytest.mark.parametrize(
    ("label", "matches"),
    [
        pytest.param("Hammer", lambda p: p.category.name == "Hammer", id="category"),
        pytest.param("MightyCraft Hardware", lambda p: p.brand.name == "MightyCraft Hardware", id="brand"),
        pytest.param("Show only eco-friendly products", lambda p: p.is_eco_friendly, id="eco-friendly"),
    ],
)
def test_정렬한_목록에_필터를_선택하면_조건에_맞는_상품만_정렬된_채로_표시됨(
    home: HomePage, catalog: list[ProductListItem], label: str, matches: Callable[[ProductListItem], bool]
) -> None:
    by_name = sorted(catalog, key=lambda p: p.name.lower())
    expected = [p for p in by_name if matches(p)]
    assert 0 < len(expected) < len(catalog), "필터의 효과를 확인할 수 없는 데이터"
    home.sort_by("name,asc")
    expect(home.names).to_have_text(names(by_name[:PER_PAGE]))

    home.filter_by(label)

    expect(home.names).to_have_text(names(expected[:PER_PAGE]))


def test_검색하면_이름에_검색어가_든_상품과_검색어가_표시됨(home: HomePage, catalog: list[ProductListItem]) -> None:
    expected = [p for p in catalog if "pliers" in p.name.lower().split()]
    assert expected, "비교할 상품이 없음"

    home.search("pliers")

    expect(home.search_caption).to_have_text("Searched for: pliers")
    expect(home.names).to_have_text(names(expected))


def test_검색_결과가_없으면_안내_문구가_표시됨(home: HomePage) -> None:
    home.search("zzzznotfound")

    expect(home.no_results).to_have_text("There are no products found.")
    expect(home.names).to_have_count(0)


def test_검색을_초기화하면_처음_목록으로_돌아감(home: HomePage, catalog: list[ProductListItem]) -> None:
    home.search("pliers")
    expect(home.search_caption).to_be_visible()

    home.reset_search()

    expect(home.names).to_have_text(names(catalog[:PER_PAGE]))
    expect(home.search_caption).to_have_count(0)


def test_상품을_선택하면_상세_화면에_같은_상품이_표시됨(
    page: Page, home: HomePage, catalog: list[ProductListItem]
) -> None:
    product = catalog[0]

    home.open_product(product.name)

    detail = ProductDetailPage(page)
    expect(page).to_have_url(f"/product/{product.id}")
    expect(detail.name).to_have_text(product.name)
    expect(detail.price).to_have_text(f"{product.price:.2f}")
    expect(detail.category).to_have_text(product.category.name)
    expect(detail.brand).to_have_text(product.brand.name)


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-006: 정렬하면 목록은 1페이지인데 표시는 그대로임")
def test_다른_페이지에서_정렬하면_페이지_표시도_1로_돌아감(home: HomePage, catalog: list[ProductListItem]) -> None:
    with precondition():
        home.go_to_page(3)
        expect(home.active_page).to_have_text("3")
        home.sort_by("price,asc")
        # 목록은 정렬된 첫 페이지로 바뀐다.
        expect(home.prices).to_have_text(prices(sorted(catalog, key=lambda p: p.price)[:PER_PAGE]))

    expect(home.active_page).to_have_text("1")


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-007: 정렬을 고른 뒤 검색하면 정렬이 적용되지 않음")
def test_정렬을_고른_뒤_검색하면_검색_결과도_정렬됨(home: HomePage, catalog: list[ProductListItem]) -> None:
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


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-008: 늦게 온 이전 응답이 검색 결과를 덮어씀")
def test_첫_목록이_늦게_도착해도_검색_결과가_유지됨(page: Page, catalog: list[ProductListItem]) -> None:
    expected = names([p for p in catalog if "pliers" in p.name.lower().split()])
    held: list[Route] = []
    home = HomePage(page)

    with precondition():
        # 첫 목록 요청을 붙잡아 두고, 그 사이에 검색을 끝낸다.
        page.route("**/products", held.append)
        page.goto("/")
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
