"""비밀 값이 리포트와 로그에 남지 않게 하는 처리."""

import allure

from toolshop.masking import Secret, mask, mask_exception
from toolshop.users import generate_password

pytestmark = allure.feature("테스트 도구")


@allure.title("비밀번호와 토큰을 깊이와 대소문자에 관계없이 가림")
def test_mask_hides_secrets_at_any_depth_and_case() -> None:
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


@allure.title("원래 값은 바꾸지 않음")
def test_mask_does_not_modify_original() -> None:
    # 원래 값이 바뀌면 가린 비밀번호로 실제 요청을 보내게 된다.
    value = {"password": "secret"}

    mask(value)

    assert value == {"password": "secret"}


@allure.title("Secret은 값은 그대로이고 repr만 가려짐")
def test_secret_keeps_value_and_masks_only_repr() -> None:
    secret = Secret("secret-1")

    assert secret == "secret-1"
    assert f"{secret}" == "secret-1"
    assert "secret-1" not in repr({"token": secret})


@allure.title("예외와 원인 예외의 메시지에서 비밀번호와 토큰을 가림")
def test_mask_exception_hides_secrets_in_message_and_cause() -> None:
    password, token = str(generate_password()), "eyJhbGci.eyJpc3Mi.c2ln-_1"
    cause = AssertionError(f'textbox "Password": {password}')
    error = RuntimeError(f"준비 실패: {token}")
    error.__cause__ = cause

    mask_exception(error)

    assert str(cause) == 'textbox "Password": ***'
    assert str(error) == "준비 실패: ***"
