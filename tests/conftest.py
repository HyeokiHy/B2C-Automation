"""모든 테스트가 함께 쓰는 fixture."""

from collections.abc import Iterator

import pytest
from playwright.sync_api import APIRequestContext, Playwright

from toolshop.config import API_URL


@pytest.fixture(scope="session")
def api(playwright: Playwright) -> Iterator[APIRequestContext]:
    """API 서버로 요청을 보내는 context. 테스트 세션 전체에서 하나를 공유한다.

    로그인 토큰 같은 상태를 담지 않으므로 공유해도 테스트끼리 영향을 주지 않는다.
    """
    context = playwright.request.new_context(
        base_url=API_URL,
        extra_http_headers={"Accept": "application/json"},
    )
    yield context
    context.dispose()
