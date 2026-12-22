"""리포트에 첨부하기 전에 비밀 값을 가리는 처리."""

import allure

from toolshop.api import mask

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
