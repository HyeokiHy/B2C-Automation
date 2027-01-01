"""모든 테스트가 함께 쓰는 fixture."""

import os
import platform
import warnings
from collections.abc import Callable, Generator, Iterator
from datetime import datetime
from itertools import islice
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Playwright

from tests.known_bugs import pytest_runtest_setup  # noqa: F401  # pytest가 이 파일에서 찾아 실행한다
from tests.summary import RESET_NOTICE, build_summary
from toolshop.api import ApiClient
from toolshop.carts import create_cart
from toolshop.config import ADMIN_EMAIL, ADMIN_PASSWORD, API_URL, BASE_URL
from toolshop.demo_reset import E2E_RUN_MINUTES, crossed_reset, seconds_until_safe
from toolshop.invoices import find_billing_address
from toolshop.masking import mask_exception
from toolshop.products import SINGLE_ITEM_PRODUCT, ProductPage, get_page, is_in_stock
from toolshop.schemas import ProductListItem
from toolshop.users import Account, AdminClient, AdminError, register

CREATED_USERS = pytest.StashKey[list[str]]()
STARTED_AT = pytest.StashKey[datetime]()


def pytest_configure(config: pytest.Config) -> None:
    config.stash[CREATED_USERS] = []
    config.stash[STARTED_AT] = datetime.now()


def pytest_report_header() -> str | None:
    """초기화 시간대에 직접 실행하면 알린다. 한두 개만 실행하는 경우도 있어 기다리지는 않는다."""
    if seconds_until_safe(datetime.now(), E2E_RUN_MINUTES):
        return "주의: 데모 데이터가 매시 정각에 초기화됩니다. 지금 시작한 API·E2E 테스트는 실패할 수 있습니다."
    return None


def is_worker(config: pytest.Config) -> bool:
    """병렬 실행에서 메인 프로세스가 아니라 테스트를 나눠 실행하는 프로세스인지."""
    return hasattr(config, "workeroutput")


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node: Any) -> None:
    """병렬 실행에서 프로세스 하나가 끝나면, 그 프로세스가 만든 계정을 메인 프로세스가 넘겨받는다."""
    node.config.stash[CREATED_USERS] += getattr(node, "workeroutput", {}).get("created_users", [])


def pytest_sessionfinish(session: pytest.Session) -> None:
    created = session.config.stash[CREATED_USERS]
    if is_worker(session.config):
        session.config.workeroutput["created_users"] = created  # type: ignore[attr-defined]  # xdist가 추가하는 속성
        return
    delete_users(created)
    write_environment(session.config)


def delete_users(user_ids: list[str]) -> None:
    """테스트가 만든 계정을 지운다.

    프로세스마다 관리자로 로그인하면 비밀번호가 틀렸을 때 여러 번 연속으로 틀려 계정이 잠길 수 있다.
    그래서 메인 프로세스에서 한 번만 로그인한다. 뒷정리이므로 실패해도 테스트 결과를 바꾸지 않고 경고만 남긴다.
    """
    if not user_ids:
        return
    if not (ADMIN_EMAIL and ADMIN_PASSWORD):
        warnings.warn("관리자 계정이 설정되지 않아 테스트 계정을 삭제하지 않습니다.", stacklevel=1)
        return
    admin = AdminClient(ADMIN_EMAIL, ADMIN_PASSWORD)
    for user_id in user_ids:
        try:
            admin.delete_user(user_id)
        except AdminError as e:
            warnings.warn(f"테스트 계정이 남아 있음 ({user_id}): {e}", stacklevel=1)


def write_environment(config: pytest.Config) -> None:
    """Allure 리포트의 Environment에 실행 환경을 남긴다."""
    results_dir = config.getoption("--alluredir", default=None)
    if results_dir and Path(results_dir).is_dir():
        lines = [f"BASE_URL={BASE_URL}", f"API_URL={API_URL}", f"Python={platform.python_version()}"]
        Path(results_dir, "environment.properties").write_text("\n".join(lines) + "\n", encoding="utf-8")


def pytest_terminal_summary(terminalreporter: pytest.TerminalReporter, config: pytest.Config) -> None:
    """실행 중 데이터가 초기화됐으면 알리고, GitHub Actions에서는 결과 요약을 실행 화면에 남긴다."""
    data_reset = crossed_reset(config.stash[STARTED_AT], datetime.now())
    if data_reset and (terminalreporter.stats.get("failed") or terminalreporter.stats.get("error")):
        terminalreporter.write_line(RESET_NOTICE, yellow=True)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path and not is_worker(config):
        with Path(path).open("a", encoding="utf-8") as file:
            file.write(build_summary(terminalreporter.stats, data_reset=data_reset))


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


@pytest.fixture
def delete_later(pytestconfig: pytest.Config) -> Callable[[str], None]:
    """넘겨받은 id의 계정을 전체 테스트가 끝난 뒤 지운다."""
    return pytestconfig.stash[CREATED_USERS].append


@pytest.fixture
def create_user(api: ApiClient, delete_later: Callable[[str], None]) -> Callable[[], Account]:
    """새 계정을 만드는 함수. 만든 계정은 전체 테스트가 끝난 뒤 지운다."""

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
    """담기만 하고 주문하지 않는 테스트에 쓸 상품 3개."""
    return find_products(api, page=1)


@pytest.fixture
def products_to_order(api: ApiClient) -> list[ProductListItem]:
    """주문까지 하는 테스트에 쓸 상품 3개.

    주문하면 재고가 줄어 품절될 수 있다. 다른 테스트에 영향을 주지 않도록 products와 다른 상품을 쓴다.
    """
    return find_products(api, page=2)


def find_products(api: ApiClient, page: int) -> list[ProductListItem]:
    """바로 살 수 있고 정가로 계산되는 상품 3개.

    품절, 대여 상품, 한 개만 담을 수 있는 상품, 할인이 적용될 수 있는 친환경 상품은 뺀다.
    """
    listed = (
        p
        for p in get_page(api, "/products", ProductPage, page=page).data
        if p.in_stock and not p.is_rental and not p.is_eco_friendly and p.name != SINGLE_ITEM_PRODUCT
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
    """주문하는 계정. 삭제할 수 없어 데모 데이터가 초기화될 때까지 남는다.

    병렬로 실행하면 프로세스마다 하나씩 만들어져, 다른 프로세스의 주문과 섞이지 않는다.
    """
    return register(api)


@pytest.fixture(scope="session")
def billing(api: ApiClient) -> dict[str, str]:
    return find_billing_address(api)
