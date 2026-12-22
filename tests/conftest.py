"""모든 테스트가 함께 쓰는 fixture."""

import warnings
from collections.abc import Callable, Iterator

import pytest
from playwright.sync_api import APIRequestContext, Playwright

from toolshop.config import ADMIN_EMAIL, ADMIN_PASSWORD, API_URL
from toolshop.users import Account, AdminClient, AdminError, register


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
def create_user(api: APIRequestContext, delete_later: Callable[[str], None]) -> Callable[[], Account]:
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
