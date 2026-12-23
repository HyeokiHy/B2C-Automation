"""인증 API: POST /users/login, GET /users/me, /users/refresh, /users/logout"""

import allure
import pytest
from playwright.sync_api import APIResponse

from toolshop.api import ApiClient
from toolshop.schemas import AuthErrorResponse, ErrorResponse, LoginResponse, UserProfile
from toolshop.users import Account, bearer, generate_password, get_token, unique_email

pytestmark = [pytest.mark.api, allure.feature("인증")]

LOCKED = "Account locked, too many failed attempts. Please contact the administrator."


def login(api: ApiClient, email: str, password: str) -> APIResponse:
    return api.post("/users/login", data={"email": email, "password": password})


def get_with_token(api: ApiClient, path: str, token: str) -> APIResponse:
    return api.get(path, headers=bearer(token))


def assert_unauthorized(res: APIResponse) -> None:
    assert res.status == 401
    assert ErrorResponse.model_validate(res.json()).message == "Unauthorized"


@allure.title("로그인하면 토큰을 받고 그 토큰으로 내 정보를 조회할 수 있음")
def test_login_returns_token_that_can_fetch_own_profile(api: ApiClient, user: Account) -> None:
    res = login(api, user.email, user.password)

    assert res.status == 200
    body = LoginResponse.model_validate(res.json())
    assert body.token_type == "bearer"
    assert body.expires_in == 300

    me = get_with_token(api, "/users/me", body.access_token)
    assert me.status == 200
    profile = UserProfile.model_validate(me.json())
    assert (profile.id, profile.email) == (user.id, user.email)


@allure.title("로그인할 때 이메일의 대소문자를 구분하지 않음")
def test_login_ignores_email_case(api: ApiClient, user: Account) -> None:
    assert login(api, user.email.upper(), user.password).status == 200


@allure.title("비밀번호가 틀린 경우와 없는 계정의 응답이 같음")
def test_wrong_password_and_unknown_account_return_same_response(api: ApiClient, user: Account) -> None:
    # 응답이 다르면 어떤 이메일이 가입되어 있는지 알아낼 수 있다.
    wrong_password = login(api, user.email, generate_password())
    unknown_email = login(api, unique_email(), generate_password())

    assert wrong_password.status == unknown_email.status == 401
    assert wrong_password.json() == unknown_email.json()
    assert AuthErrorResponse.model_validate(wrong_password.json()).error == "Unauthorized"


@allure.title("이메일과 비밀번호가 비어 있으면 로그인할 수 없음")
def test_login_requires_email_and_password(api: ApiClient) -> None:
    res = login(api, "", "")

    assert res.status == 401
    assert AuthErrorResponse.model_validate(res.json()).error == "Invalid login request"


@allure.title("비밀번호를 3번 틀리면 계정이 잠겨 맞는 비밀번호로도 로그인할 수 없음")
def test_account_is_locked_after_three_wrong_passwords(api: ApiClient, user: Account) -> None:
    for attempt in range(1, 4):
        assert login(api, user.email, generate_password()).status == 401, f"{attempt}번째 시도"

    res = login(api, user.email, user.password)

    assert res.status == 423
    assert AuthErrorResponse.model_validate(res.json()).error == LOCKED


@allure.title("로그인에 성공하면 틀린 횟수가 초기화됨")
def test_successful_login_resets_failed_attempts(api: ApiClient, user: Account) -> None:
    # 초기화되지 않으면 둘째 묶음에서 누적 4번이 되어 잠긴다.
    for _ in range(2):
        for _ in range(2):
            assert login(api, user.email, generate_password()).status == 401
        assert login(api, user.email, user.password).status == 200


@allure.title("올바른 토큰이 없으면 내 정보를 조회할 수 없음 [{param_id}]")
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer invalid"}], ids=["no-token", "invalid-token"])
def test_profile_requires_valid_token(api: ApiClient, headers: dict[str, str]) -> None:
    assert_unauthorized(api.get("/users/me", headers=headers))


@allure.title("토큰을 갱신하면 새 토큰만 쓸 수 있음")
def test_refresh_replaces_old_token(api: ApiClient, user: Account) -> None:
    old = get_token(api, user)

    res = get_with_token(api, "/users/refresh", old)

    assert res.status == 200
    new = LoginResponse.model_validate(res.json()).access_token
    assert get_with_token(api, "/users/me", new).status == 200
    assert_unauthorized(get_with_token(api, "/users/me", old))


@allure.title("로그아웃하면 토큰을 더 쓸 수 없음")
def test_logout_invalidates_token(api: ApiClient, user: Account) -> None:
    token = get_token(api, user)

    res = get_with_token(api, "/users/logout", token)

    assert res.status == 200
    assert res.json() == {"message": "Successfully logged out"}
    assert_unauthorized(get_with_token(api, "/users/me", token))


@allure.title("일반 사용자는 자기 계정을 삭제할 수 없음")
def test_regular_user_cannot_delete_own_account(api: ApiClient, user: Account) -> None:
    token = get_token(api, user)

    res = api.delete(f"/users/{user.id}", headers=bearer(token))

    assert res.status == 403
    assert ErrorResponse.model_validate(res.json()).message == "Forbidden"
    assert get_with_token(api, "/users/me", token).status == 200  # 실제로 지워지지 않았다
