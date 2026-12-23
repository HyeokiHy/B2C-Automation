"""알려진 결함 목록과 실행 결과 요약."""

import allure
import pytest

from tests.known_bugs import KnownBug, parse
from tests.summary import build_summary

pytestmark = allure.feature("테스트 도구")

BUGS = {
    "BUG-001": KnownBug("BUG-001", "이메일 형식을 확인하지 않음"),
    "BUG-002": KnownBug("BUG-002", "수량이 99를 넘음"),
}


def report(name: str, *, longrepr: str | None = None, xfail_reason: str | None = None) -> pytest.TestReport:
    outcome: pytest.TestReport = pytest.TestReport(
        nodeid=f"tests/test_a.py::{name}",
        location=("tests/test_a.py", 1, name),
        keywords={},
        outcome="failed" if longrepr else "passed",
        longrepr=longrepr,
        when="call",
    )
    if xfail_reason:
        outcome.wasxfail = xfail_reason
    return outcome


@allure.title("문서의 제목에서 결함 번호, 이름, 링크를 읽음")
def test_known_bugs_are_read_from_document_headings() -> None:
    bugs = parse("# 알려진 결함\n\n## BUG-001 새로고침하면 (가끔) 사라짐, 확인 중\n\n- 테스트: ...\n\n## 참고\n")

    assert list(bugs) == ["BUG-001"]
    assert bugs["BUG-001"].title == "새로고침하면 (가끔) 사라짐, 확인 중"
    assert bugs["BUG-001"].url.endswith("/docs/known-bugs.md#bug-001-새로고침하면-가끔-사라짐-확인-중")


@allure.title("요약에 결과별 개수와 재현된 결함, 확인하지 않은 결함이 나옴")
def test_summary_lists_reproduced_and_unchecked_bugs() -> None:
    summary = build_summary(
        {"passed": [report("test_a"), report("test_b")], "xfailed": [report("test_c", xfail_reason="BUG-001: 설명")]},
        BUGS,
    )

    assert "| 2 | 1 | 0 | 0 |" in summary
    assert f"| [BUG-001]({BUGS['BUG-001'].url}) | 이메일 형식을 확인하지 않음 |" in summary
    assert "이번 실행에서 확인하지 않은 알려진 결함: BUG-002" in summary
    assert "### 실패" not in summary


@allure.title("요약에서 고쳐진 결함은 일반 실패와 구분되고 오류 메시지는 나오지 않음")
def test_summary_separates_fixed_bugs_from_failures_and_hides_messages() -> None:
    summary = build_summary(
        {
            "failed": [
                report("test_a", longrepr="AssertionError: 주소 qa@example.com"),
                report("test_b", longrepr="[XPASS(strict)] BUG-002: 설명"),
            ]
        },
        BUGS,
    )

    failures, fixed = summary.split("### 고쳐진 것으로 보이는 결함")
    assert "| 0 | 0 | 2 | 0 |" in failures
    assert "- `tests/test_a.py::test_a`" in failures
    assert "- `tests/test_a.py::test_b` (BUG-002)" in fixed
    assert "qa@example.com" not in summary
    assert "이번 실행에서 확인하지 않은 알려진 결함: BUG-001" in summary


@allure.title("요약에서 사이트 장애로 보이는 실패를 구분함 [{param_id}]")
@pytest.mark.parametrize(
    ("message", "is_site_error"),
    [
        pytest.param("TimeoutError: APIRequestContext.fetch: Timeout 30000ms exceeded.", True, id="api-timeout"),
        pytest.param("Error: Page.goto: net::ERR_CONNECTION_RESET at https://example.com/", True, id="page-connection"),
        pytest.param(
            'RuntimeError: 테스트 계정 생성 실패: 500 {"message":"Something went wrong"}', True, id="setup-500"
        ),
        pytest.param(
            "assert 500 == 404\n + where 500 = <APIResponse url='/brands/x' status=500 ...>", True, id="status-500"
        ),
        pytest.param(
            "assert 200 == 404\n + where 200 = <APIResponse url='/brands/x' status=200 ...>", False, id="status-200"
        ),
        pytest.param("TimeoutError: Locator.click: Timeout 30000ms exceeded.", False, id="element-timeout"),
        pytest.param("Expected: $500.00\nActual: $502.10", False, id="amount"),
    ],
)
def test_summary_separates_site_errors_from_other_failures(message: str, is_site_error: bool) -> None:
    summary = build_summary({"failed": [report("test_a", longrepr=message)]}, BUGS)

    assert ("### 사이트가 응답하지 않거나 5xx를 돌려준 실패" in summary) == is_site_error
    assert ("### 실패" in summary) != is_site_error
