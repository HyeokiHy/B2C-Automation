"""인증 API: POST /users/login, GET /users/me, /users/refresh, /users/logout"""

import pytest
from playwright.sync_api import APIRequestContext, APIResponse

from toolshop.schemas import AuthErrorResponse, ErrorResponse, LoginResponse, UserProfile
from toolshop.users import Account, generate_password, unique_email

pytestmark = pytest.mark.api

LOCKED = "Account locked, too many failed attempts. Please contact the administrator."


def login(api: APIRequestContext, email: str, password: str) -> APIResponse:
    return api.post("/users/login", data={"email": email, "password": password})


def get_token(api: APIRequestContext, user: Account) -> str:
    res = login(api, user.email, user.password)
    assert res.status == 200, res.text()
    return LoginResponse.model_validate(res.json()).access_token


def get_with_token(api: APIRequestContext, path: str, token: str) -> APIResponse:
    return api.get(path, headers={"Authorization": f"Bearer {token}"})


def assert_unauthorized(res: APIResponse) -> None:
    assert res.status == 401
    assert ErrorResponse.model_validate(res.json()).message == "Unauthorized"


def test_로그인하면_토큰을_받고_그_토큰으로_내_정보를_조회할_수_있음(api: APIRequestContext, user: Account) -> None:
    res = login(api, user.email, user.password)

    assert res.status == 200
    body = LoginResponse.model_validate(res.json())
    assert body.token_type == "bearer"
    assert body.expires_in == 300

    me = get_with_token(api, "/users/me", body.access_token)
    assert me.status == 200
    profile = UserProfile.model_validate(me.json())
    assert (profile.id, profile.email) == (user.id, user.email)


def test_로그인할_때_이메일의_대소문자를_구분하지_않음(api: APIRequestContext, user: Account) -> None:
    assert login(api, user.email.upper(), user.password).status == 200


def test_비밀번호가_틀린_경우와_없는_계정의_응답이_같음(api: APIRequestContext, user: Account) -> None:
    # 응답이 다르면 어떤 이메일이 가입되어 있는지 알아낼 수 있다.
    wrong_password = login(api, user.email, generate_password())
    unknown_email = login(api, unique_email(), generate_password())

    assert wrong_password.status == unknown_email.status == 401
    assert wrong_password.json() == unknown_email.json()
    assert AuthErrorResponse.model_validate(wrong_password.json()).error == "Unauthorized"


def test_이메일과_비밀번호가_비어_있으면_로그인할_수_없음(api: APIRequestContext) -> None:
    res = login(api, "", "")

    assert res.status == 401
    assert AuthErrorResponse.model_validate(res.json()).error == "Invalid login request"


def test_비밀번호를_3번_틀리면_계정이_잠겨_맞는_비밀번호로도_로그인할_수_없음(
    api: APIRequestContext, user: Account
) -> None:
    for attempt in range(1, 4):
        assert login(api, user.email, generate_password()).status == 401, f"{attempt}번째 시도"

    res = login(api, user.email, user.password)

    assert res.status == 423
    assert AuthErrorResponse.model_validate(res.json()).error == LOCKED


def test_로그인에_성공하면_틀린_횟수가_초기화됨(api: APIRequestContext, user: Account) -> None:
    # 초기화되지 않으면 둘째 묶음에서 누적 4번이 되어 잠긴다.
    for _ in range(2):
        for _ in range(2):
            assert login(api, user.email, generate_password()).status == 401
        assert login(api, user.email, user.password).status == 200


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer invalid"}], ids=["no-token", "invalid-token"])
def test_올바른_토큰이_없으면_내_정보를_조회할_수_없음(api: APIRequestContext, headers: dict[str, str]) -> None:
    assert_unauthorized(api.get("/users/me", headers=headers))


def test_토큰을_갱신하면_새_토큰만_쓸_수_있음(api: APIRequestContext, user: Account) -> None:
    old = get_token(api, user)

    res = get_with_token(api, "/users/refresh", old)

    assert res.status == 200
    new = LoginResponse.model_validate(res.json()).access_token
    assert get_with_token(api, "/users/me", new).status == 200
    assert_unauthorized(get_with_token(api, "/users/me", old))


def test_로그아웃하면_토큰을_더_쓸_수_없음(api: APIRequestContext, user: Account) -> None:
    token = get_token(api, user)

    res = get_with_token(api, "/users/logout", token)

    assert res.status == 200
    assert res.json() == {"message": "Successfully logged out"}
    assert_unauthorized(get_with_token(api, "/users/me", token))


def test_일반_사용자는_자기_계정을_삭제할_수_없음(api: APIRequestContext, user: Account) -> None:
    token = get_token(api, user)

    res = api.delete(f"/users/{user.id}", headers={"Authorization": f"Bearer {token}"})

    assert res.status == 403
    assert ErrorResponse.model_validate(res.json()).message == "Forbidden"
    assert get_with_token(api, "/users/me", token).status == 200  # 실제로 지워지지 않았다
