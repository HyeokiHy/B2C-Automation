"""테스트 계정 생성과 삭제. 정책은 docs/decisions/0003-test-accounts.md에 정리한다."""

import json
import secrets
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from toolshop.api import ApiClient
from toolshop.config import API_URL
from toolshop.masking import PASSWORD_PREFIX, Secret
from toolshop.schemas import LoginResponse, RegisteredUser


@dataclass(frozen=True)
class Account:
    id: str
    email: str
    password: str = field(repr=False)  # 실패 메시지에 비밀번호가 찍히지 않게 한다


def unique_email() -> str:
    return f"qa-{secrets.token_hex(8)}@example.com"


def generate_password() -> Secret:
    """가입 규칙(8자 이상, 대·소문자, 숫자, 기호)을 만족하는 무작위 비밀번호."""
    return Secret(f"{PASSWORD_PREFIX}{secrets.token_urlsafe(12)}")


def registration_data(**overrides: str) -> dict[str, str]:
    """가입에 필요한 필수 항목."""
    return {
        "first_name": "QA",
        "last_name": "Tester",
        "email": unique_email(),
        "password": generate_password(),
    } | overrides


def register(api: ApiClient) -> Account:
    data = registration_data()
    res = api.post("/users/register", data=data)
    if res.status != 201:
        raise RuntimeError(f"테스트 계정 생성 실패: {res.status} {res.text()}")
    user = RegisteredUser.model_validate(res.json())
    return Account(id=user.id, email=data["email"], password=data["password"])


def get_token(api: ApiClient, account: Account) -> Secret:
    res = api.post("/users/login", data={"email": account.email, "password": account.password})
    if res.status != 200:
        raise RuntimeError(f"테스트 계정 로그인 실패: {res.status} {res.text()}")
    return Secret(LoginResponse.model_validate(res.json()).access_token)


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": Secret(f"Bearer {token}")}


class AdminError(Exception):
    """관리자 요청 실패. 메시지에 관리자 계정 정보를 넣지 않는다."""


class AdminClient:
    """관리자 계정으로 테스트 계정을 지운다.

    Playwright API로 보낸 요청은 본문과 헤더까지 trace에 기록된다. 실패한 테스트의 trace는
    리포트에 첨부될 수 있으므로, 관리자 요청은 trace와 무관한 표준 라이브러리로 보낸다.
    """

    # 토큰 유효 시간은 300초. 만료 직전에 쓰지 않도록 여유를 둔다.
    _TOKEN_MARGIN = 60

    def __init__(self, email: str, password: str) -> None:
        self._email = email
        self._password = password
        self._token = ""
        self._token_expires_at = 0.0
        self._login_failed = False

    def delete_user(self, user_id: str) -> None:
        status, _ = self._request("DELETE", f"/users/{user_id}", token=self._get_token())
        if status != 204:
            raise AdminError(f"계정 삭제 실패: {status}")

    def _get_token(self) -> str:
        if time.monotonic() < self._token_expires_at:
            return self._token
        # 관리자 계정도 여러 번 틀리면 잠긴다. 한 번 거부되면 다시 시도하지 않는다.
        if self._login_failed:
            raise AdminError("앞선 관리자 로그인이 거부되어 다시 시도하지 않음")
        status, body = self._request("POST", "/users/login", data={"email": self._email, "password": self._password})
        if status != 200:
            self._login_failed = True
            raise AdminError(f"관리자 로그인 실패: {status}")
        login = LoginResponse.model_validate_json(body)
        self._token = login.access_token
        self._token_expires_at = time.monotonic() + login.expires_in - self._TOKEN_MARGIN
        return self._token

    @staticmethod
    def _request(
        method: str, path: str, *, token: str | None = None, data: dict[str, str] | None = None
    ) -> tuple[int, bytes]:
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        body = None if data is None else json.dumps(data).encode()
        request = urllib.request.Request(API_URL + path, method=method, headers=headers, data=body)
        try:
            with urllib.request.urlopen(request, timeout=20) as res:
                return res.status, res.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()
        except OSError as e:  # 연결 실패, 시간 초과
            raise AdminError(f"관리자 요청 연결 실패: {e}") from None
