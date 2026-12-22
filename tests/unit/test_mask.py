"""비밀 값이 리포트와 로그에 남지 않게 하는 처리."""

import allure

from toolshop.masking import Secret, mask, mask_exception
from toolshop.users import generate_password

pytestmark = allure.feature("테스트 도구")


def test_비밀번호와_토큰을_깊이와_대소문자에_관계없이_가림() -> None:
    value = {
        "headers": {"Authorization": "Bearer secret-1"},
        "data": {"email": "qa@example.com", "password": "secret-2"},
        "items": [{"access_token": "secret-3", "expires_in": 300}],
    }

    masked = mask(value)

    assert masked == {
        "headers": {"Authorization": "***"},
        "data": {"email": "qa@example.com", "password": "***"},
        "items": [{"access_token": "***", "expires_in": 300}],
    }


def test_원래_값은_바꾸지_않음() -> None:
    # 원래 값이 바뀌면 가린 비밀번호로 실제 요청을 보내게 된다.
    value = {"password": "secret"}

    mask(value)

    assert value == {"password": "secret"}


def test_Secret은_값은_그대로이고_repr만_가려짐() -> None:
    secret = Secret("secret-1")

    assert secret == "secret-1"
    assert f"{secret}" == "secret-1"
    assert "secret-1" not in repr({"token": secret})


def test_예외와_원인_예외의_메시지에서_비밀번호와_토큰을_가림() -> None:
    password, token = str(generate_password()), "eyJhbGci.eyJpc3Mi.c2ln-_1"
    cause = AssertionError(f'textbox "Password": {password}')
    error = RuntimeError(f"준비 실패: {token}")
    error.__cause__ = cause

    mask_exception(error)

    assert str(cause) == 'textbox "Password": ***'
    assert str(error) == "준비 실패: ***"
