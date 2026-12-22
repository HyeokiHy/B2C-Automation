"""비밀번호와 토큰이 리포트와 로그에 남지 않게 하는 처리."""

import re
from collections.abc import Mapping

SECRET_KEYS = {"password", "access_token", "authorization"}
MASK = "***"

# 테스트가 만드는 비밀번호의 앞부분. 오류 메시지 안에서도 찾아 가릴 수 있게 정해 둔다.
PASSWORD_PREFIX = "Qa#1"
_SECRET_TEXT = re.compile(rf"{re.escape(PASSWORD_PREFIX)}[\w-]+|eyJ[\w-]+\.[\w-]+\.[\w-]+")


class Secret(str):
    """쓸 때는 일반 문자열과 같고, repr만 가려진다. pytest는 실패한 테스트의 인자를 repr로 출력한다."""

    __slots__ = ()

    def __repr__(self) -> str:
        return repr(MASK)


def mask(value: object) -> object:
    """dict와 list를 끝까지 따라가며 비밀 값을 가린 사본을 만든다."""
    if isinstance(value, Mapping):
        return {k: MASK if str(k).lower() in SECRET_KEYS else mask(v) for k, v in value.items()}
    if isinstance(value, list):
        return [mask(v) for v in value]
    return value


def mask_text(text: str) -> str:
    """문장 속에 들어 있는 테스트 비밀번호와 토큰(JWT)을 가린다."""
    return _SECRET_TEXT.sub(MASK, text)


def mask_exception(error: BaseException) -> None:
    """예외와 그 원인이 된 예외들의 메시지를 가린다.

    Playwright는 expect가 실패하면 화면의 입력값을, 입력이 실패하면 입력하려던 값을 메시지에 넣는다.
    """
    current: BaseException | None = error
    while current is not None:
        current.args = tuple(mask_text(arg) if isinstance(arg, str) else arg for arg in current.args)
        for name in ("msg", "_message"):  # pytest.fail과 Playwright 예외는 메시지를 따로 갖고 있다
            text = getattr(current, name, None)
            if isinstance(text, str):
                setattr(current, name, mask_text(text))
        current = current.__cause__ or current.__context__
