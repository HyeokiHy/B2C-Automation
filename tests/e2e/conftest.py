"""브라우저 테스트가 함께 쓰는 설정과 fixture."""

from collections.abc import Generator
from typing import Any

import allure
import pytest
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, Playwright

from toolshop.config import BASE_URL, CHROMIUM_PATH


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


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    """테스트가 실패하면 그 순간의 화면을 Allure 리포트에 첨부한다. 알려진 결함(xfail)도 포함한다."""
    report = yield
    page = getattr(item, "funcargs", {}).get("page")
    if report.when == "call" and call.excinfo is not None and isinstance(page, Page):
        try:
            screenshot = page.screenshot(full_page=True)
        except PlaywrightError as e:  # 브라우저가 이미 닫힌 경우. 원래 실패 원인을 가리지 않는다.
            allure.attach(str(e), name="스크린샷 실패")
        else:
            allure.attach(screenshot, name=f"실패 화면 {page.url}", attachment_type=allure.attachment_type.PNG)
    return report
