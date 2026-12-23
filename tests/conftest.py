"""모든 테스트가 함께 쓰는 fixture."""

import os
import platform
import warnings
from collections.abc import Callable, Generator, Iterator
from itertools import islice
from pathlib import Path

import pytest
from playwright.sync_api import Playwright

from tests.summary import build_summary
from toolshop.api import ApiClient
from toolshop.carts import create_cart
from toolshop.config import ADMIN_EMAIL, ADMIN_PASSWORD, API_URL, BASE_URL
from toolshop.invoices import find_billing_address
from toolshop.masking import mask_exception
from toolshop.products import SINGLE_ITEM_PRODUCT, ProductPage, get_page, is_in_stock
from toolshop.schemas import ProductListItem
from toolshop.users import Account, AdminClient, AdminError, register


def pytest_sessionfinish(session: pytest.Session) -> None:
    """Allure 리포트의 Environment에 실행 환경을 남긴다."""
    results_dir = session.config.getoption("--alluredir", default=None)
    if results_dir and Path(results_dir).is_dir():
        lines = [f"BASE_URL={BASE_URL}", f"API_URL={API_URL}", f"Python={platform.python_version()}"]
        Path(results_dir, "environment.properties").write_text("\n".join(lines) + "\n", encoding="utf-8")


def pytest_terminal_summary(terminalreporter: pytest.TerminalReporter) -> None:
    """GitHub Actions에서 실행하면 결과 요약을 실행 화면에 남긴다."""
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(path).open("a", encoding="utf-8") as file:
            file.write(build_summary(terminalreporter.stats))


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """함수 이름은 영어, 리포트의 제목은 한국어로 쓴다. 제목(@allure.title)을 빠뜨린 테스트가 있으면 실행하지 않는다."""
    untitled = [
        item.nodeid
        for item in items
        if isinstance(item, pytest.Function) and not hasattr(item.function, "__allure_display_name__")
    ]
    if untitled:
        raise pytest.UsageError("@allure.title이 없는 테스트: " + ", ".join(untitled))


@pytest.hookimpl(tryfirst=True, wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    """리포트와 콘솔에 쓰기 전에 오류 메시지의 비밀 값을 가린다."""
    if call.excinfo is not None:
        mask_exception(call.excinfo.value)
    return (yield)


@pytest.fixture(scope="session")
def api(playwright: Playwright) -> Iterator[ApiClient]:
    """API 서버로 요청을 보내는 client. 테스트 세션 전체에서 하나를 공유한다.

    로그인 토큰 같은 상태를 담지 않으므로 공유해도 테스트끼리 영향을 주지 않는다.
    """
    context = playwright.request.new_context(
        base_url=API_URL,
        extra_http_headers={"Accept": "application/json"},
    )
    yield ApiClient(context)
    context.dispose()


@pytest.fixture(scope="session")
def admin() -> AdminClient | None:
    if ADMIN_EMAIL and ADMIN_PASSWORD:
        return AdminClient(ADMIN_EMAIL, ADMIN_PASSWORD)
    warnings.warn("관리자 계정이 설정되지 않아 테스트 계정을 삭제하지 않습니다.", stacklevel=1)
    return None


@pytest.fixture
def delete_later(admin: AdminClient | None) -> Iterator[Callable[[str], None]]:
    """넘겨받은 id의 계정을 테스트가 끝난 뒤 지운다.

    삭제는 뒷정리이므로 실패해도 테스트 결과를 바꾸지 않고 경고만 남긴다.
    """
    user_ids: list[str] = []
    yield user_ids.append
    if admin is None:
        return
    for user_id in user_ids:
        try:
            admin.delete_user(user_id)
        except AdminError as e:
            warnings.warn(f"테스트 계정이 남아 있음 ({user_id}): {e}", stacklevel=1)


@pytest.fixture
def create_user(api: ApiClient, delete_later: Callable[[str], None]) -> Callable[[], Account]:
    """새 계정을 만드는 함수. 만든 계정은 테스트가 끝나면 지운다."""

    def create() -> Account:
        account = register(api)
        delete_later(account.id)
        return account

    return create


@pytest.fixture
def user(create_user: Callable[[], Account]) -> Account:
    """이 테스트만 쓰는 새 계정."""
    return create_user()


@pytest.fixture
def products(api: ApiClient) -> list[ProductListItem]:
    """바로 살 수 있는 상품 3개 (품절, 대여 상품, 한 개만 담을 수 있는 상품 제외)."""
    listed = (
        p
        for p in get_page(api, "/products", ProductPage).data
        if p.in_stock and not p.is_rental and p.name != SINGLE_ITEM_PRODUCT
    )
    # 목록에는 이미 품절된 상품이 남아 있을 수 있어 상세의 재고도 확인한다.
    available = list(islice((p for p in listed if is_in_stock(api, p.id)), 3))
    assert len(available) == 3, "테스트에 쓸 상품이 부족함"
    return available


@pytest.fixture
def cart_id(api: ApiClient) -> Iterator[str]:
    """이 테스트만 쓰는 빈 장바구니."""
    cart_id = create_cart(api)
    yield cart_id
    api.delete(f"/carts/{cart_id}")


@pytest.fixture(scope="session")
def customer(api: ApiClient) -> Account:
    """주문하는 계정. 삭제할 수 없어 데모 데이터가 초기화될 때까지 남는다."""
    return register(api)


@pytest.fixture(scope="session")
def billing(api: ApiClient) -> dict[str, str]:
    return find_billing_address(api)
