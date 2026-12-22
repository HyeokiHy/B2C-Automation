"""브라우저 테스트가 함께 쓰는 설정과 fixture."""

from collections.abc import Generator
from typing import Any

import allure
import pytest
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, Playwright, StorageState
from pytest_playwright.pytest_playwright import CreateContextCallback

from toolshop.api import ApiClient
from toolshop.config import BASE_URL, CHROMIUM_PATH
from toolshop.users import Account, get_token


@pytest.fixture(scope="session", autouse=True)
def _test_id_attribute(playwright: Playwright) -> None:
    """이 사이트는 테스트용 속성으로 data-testid가 아니라 data-test를 쓴다."""
    playwright.selectors.set_test_id_attribute("data-test")


@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args: dict[str, Any]) -> dict[str, Any]:
    if not CHROMIUM_PATH:
        return browser_type_launch_args
    return browser_type_launch_args | {"executable_path": CHROMIUM_PATH}


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args: dict[str, Any]) -> dict[str, Any]:
    return browser_context_args | {"base_url": BASE_URL}


@pytest.fixture
def signed_in_account(user: Account) -> Account:
    """signed_in_page에 로그인하는 계정. 다른 계정이 필요한 테스트 파일은 이 fixture를 다시 정의한다."""
    return user


@pytest.fixture
def token(api: ApiClient, signed_in_account: Account) -> str:
    """signed_in_page가 쓰는 토큰."""
    return get_token(api, signed_in_account)


@pytest.fixture
def signed_in_page(new_context: CreateContextCallback, token: str) -> Page:
    """로그인 화면을 거치지 않고 로그인된 상태로 시작하는 페이지.

    사이트는 로그인 상태를 localStorage의 토큰으로만 구분한다. 방식은 docs/decisions/0007-login-state.md에 정리한다.
    """
    state: StorageState = {
        "cookies": [],
        "origins": [{"origin": BASE_URL, "localStorage": [{"name": "auth-token", "value": token}]}],
    }
    context = new_context(storage_state=state)
    return context.new_page()


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    """테스트가 실패하면 그 순간의 화면을 Allure 리포트에 첨부한다. 알려진 결함(xfail)도 포함한다."""
    report = yield
    page = next((v for v in getattr(item, "funcargs", {}).values() if isinstance(v, Page)), None)
    if report.when == "call" and call.excinfo is not None and page is not None:
        try:
            screenshot = page.screenshot(full_page=True)
        except PlaywrightError as e:  # 브라우저가 이미 닫힌 경우. 원래 실패 원인을 가리지 않는다.
            allure.attach(str(e), name="스크린샷 실패")
        else:
            allure.attach(screenshot, name=f"실패 화면 {page.url}", attachment_type=allure.attachment_type.PNG)
    return report
