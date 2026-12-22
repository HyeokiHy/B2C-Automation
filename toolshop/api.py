"""API 요청을 보내고 Allure 리포트에 요청과 응답을 남기는 client.

리포트는 CI artifact로 올라가므로 비밀번호와 토큰은 가린다 (docs/decisions/0004-allure-report.md).
"""

import json
import time
from collections.abc import Mapping

import allure
from playwright.sync_api import APIRequestContext, APIResponse
from playwright.sync_api import Error as PlaywrightError

SECRET_KEYS = {"password", "access_token", "authorization"}
MASK = "***"


def mask(value: object) -> object:
    """dict와 list를 끝까지 따라가며 비밀 값을 가린 사본을 만든다."""
    if isinstance(value, Mapping):
        return {k: MASK if str(k).lower() in SECRET_KEYS else mask(v) for k, v in value.items()}
    if isinstance(value, list):
        return [mask(v) for v in value]
    return value


def _attach_json(name: str, value: object) -> None:
    text = json.dumps(mask(value), ensure_ascii=False, indent=2)
    allure.attach(text, name=name, attachment_type=allure.attachment_type.JSON)


class ApiClient:
    def __init__(self, context: APIRequestContext) -> None:
        self._context = context

    def get(
        self, path: str, *, params: Mapping[str, str | int] | None = None, headers: Mapping[str, str] | None = None
    ) -> APIResponse:
        return self.fetch("GET", path, params=params, headers=headers)

    def post(self, path: str, *, data: object = None, headers: Mapping[str, str] | None = None) -> APIResponse:
        return self.fetch("POST", path, data=data, headers=headers)

    def put(self, path: str, *, data: object = None, headers: Mapping[str, str] | None = None) -> APIResponse:
        return self.fetch("PUT", path, data=data, headers=headers)

    def delete(self, path: str, *, headers: Mapping[str, str] | None = None) -> APIResponse:
        return self.fetch("DELETE", path, headers=headers)

    def fetch(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, str | int] | None = None,
        data: object = None,
        headers: Mapping[str, str] | None = None,
    ) -> APIResponse:
        request = {"params": params, "headers": headers, "data": data}
        request = {k: v for k, v in request.items() if v is not None}
        started = time.perf_counter()
        try:
            res = self._context.fetch(
                path,
                method=method,
                params=dict(params) if params is not None else None,
                headers=dict(headers) if headers is not None else None,
                data=data,
            )
        except PlaywrightError:
            with allure.step(f"{method} {path} → 응답 없음"):
                _attach_json("요청", request)
            raise
        elapsed_ms = round((time.perf_counter() - started) * 1000)
        # 상태 코드를 제목에 넣으려고 응답을 받은 뒤에 step을 만든다.
        # 그래서 Allure가 표시하는 step 시간은 요청 시간이 아니며, 실제 시간은 제목에 적는다.
        with allure.step(f"{method} {path} → {res.status} ({elapsed_ms}ms)"):
            if request:
                _attach_json("요청", request)
            self._attach_response(res)
        return res

    @staticmethod
    def _attach_response(res: APIResponse) -> None:
        text = res.text()
        if not text:
            return
        try:
            body = json.loads(text)
        except json.JSONDecodeError:
            # JSON이 아니면 어떤 값이 들었는지 알 수 없으므로 내용은 남기지 않는다.
            allure.attach(f"JSON이 아닌 응답 ({len(text)}자)", name="응답")
        else:
            _attach_json("응답", body)
