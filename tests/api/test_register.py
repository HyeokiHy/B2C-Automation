"""가입 API: POST /users/register"""

from collections.abc import Callable

import pytest
from playwright.sync_api import APIRequestContext

from toolshop.schemas import RegisteredUser
from toolshop.users import Account, registration_data

pytestmark = pytest.mark.api


def test_필수_항목만으로_가입하면_입력한_정보가_반환됨(
    api: APIRequestContext, delete_later: Callable[[str], None]
) -> None:
    data = registration_data()

    res = api.post("/users/register", data=data)

    assert res.status == 201, res.text()
    registered = RegisteredUser.model_validate(res.json())  # 스키마에 없는 password가 오면 실패한다
    delete_later(registered.id)
    assert registered.email == data["email"]
    assert registered.first_name == data["first_name"]
    assert registered.last_name == data["last_name"]


def test_이미_가입된_이메일로는_가입할_수_없음(api: APIRequestContext, user: Account) -> None:
    res = api.post("/users/register", data=registration_data(email=user.email))

    assert res.status == 409
    assert res.json() == {"email": ["A customer with this email address already exists."]}


def test_필수_항목이_없으면_항목별_오류를_반환함(api: APIRequestContext) -> None:
    res = api.post("/users/register", data={})

    assert res.status == 422
    assert res.json() == {
        "first_name": ["The first name field is required."],
        "last_name": ["The last name field is required."],
        "email": ["The email field is required."],
        "password": ["The password field is required."],
    }


@pytest.mark.parametrize(
    ("password", "errors"),
    [
        pytest.param("Aa1#", ["The password field must be at least 8 characters."], id="too-short"),
        pytest.param(
            "password",
            [
                "The password field must contain at least one uppercase and one lowercase letter.",
                "The password field must contain at least one symbol.",
                "The password field must contain at least one number.",
            ],
            id="lowercase-only",
        ),
        pytest.param(
            "Password1!",
            ["The given password has appeared in a data leak. Please choose a different password."],
            id="leaked",
        ),
    ],
)
def test_규칙에_맞지_않는_비밀번호는_이유와_함께_거부됨(
    api: APIRequestContext, password: str, errors: list[str]
) -> None:
    res = api.post("/users/register", data=registration_data(password=password))

    assert res.status == 422
    assert res.json() == {"password": errors}


# raises: 거부하지 않은 경우(AssertionError)만 알려진 결함으로 본다. 서버 오류 등은 그대로 실패한다.
# strict: 사이트가 고쳐져 통과하면 실패로 알려 준다.
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-001: 이메일 형식을 확인하지 않고 가입됨")
def test_형식이_잘못된_이메일은_거부됨(api: APIRequestContext, delete_later: Callable[[str], None]) -> None:
    data = registration_data()
    data["email"] = data["email"].replace("@example.com", "")  # @와 도메인이 없는 값

    res = api.post("/users/register", data=data)

    if res.status == 201:
        delete_later(res.json()["id"])
    elif res.status != 422:
        pytest.fail(f"예상하지 못한 응답: {res.status} {res.text()}")
    assert res.status == 422
