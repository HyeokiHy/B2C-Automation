"""GitHub Actions의 실행 화면(Summary)에 보여 줄 결과 요약."""

import re
from collections.abc import Mapping, Sequence

import pytest

from tests.known_bugs import KNOWN_BUGS, KnownBug

# 연결 실패와 시간 초과(API, 화면), 서버 오류 응답
SITE_ERROR = re.compile(r"APIRequestContext\.\w+: |net::ERR_|status=5\d\d|(?:실패|응답|못함):? 5\d\d\b")


RESET_NOTICE = "실행 중에 정각이 지나 데모 데이터가 초기화됐습니다. 401이나 404로 실패했다면 그 영향일 수 있습니다."


def build_summary(
    stats: Mapping[str, Sequence[object]],
    known_bugs: Mapping[str, KnownBug] = KNOWN_BUGS,
    *,
    data_reset: bool = False,
) -> str:
    """stats는 pytest가 결과별로 모은 목록이다. 비밀 값이 섞일 수 있는 오류 메시지는 넣지 않는다."""
    reports = {
        name: [r for r in stats.get(name, []) if isinstance(r, pytest.TestReport | pytest.CollectReport)]
        for name in ("passed", "xfailed", "failed", "error", "skipped")
    }
    fixed = [r for r in reports["failed"] if str(r.longrepr).startswith("[XPASS(strict)]")]
    broken = [r for r in reports["failed"] if r not in fixed] + reports["error"]
    site_errors = [r for r in broken if SITE_ERROR.search(str(r.longrepr))]
    others = [r for r in broken if r not in site_errors]
    reproduced = {bug_id for r in reports["xfailed"] for bug_id in _bug_ids(str(getattr(r, "wasxfail", "")))}
    checked = reproduced | {bug_id for r in fixed for bug_id in _bug_ids(str(r.longrepr))}

    counts = [len(reports["passed"]), len(reports["xfailed"]), len(broken) + len(fixed), len(reports["skipped"])]
    lines = [
        "## 테스트 결과",
        "",
        "| 통과 | 알려진 결함 | 실패 | 건너뜀 |",
        "|---|---|---|---|",
        f"| {' | '.join(map(str, counts))} |",
    ]
    if data_reset and broken:
        lines += ["", RESET_NOTICE]
    if others:
        lines += ["", "### 실패", "", *(f"- `{r.nodeid}`" for r in others)]
    if site_errors:
        lines += ["", "### 사이트가 응답하지 않거나 5xx를 돌려준 실패", ""]
        lines += ["일시적인 장애일 수 있습니다. 한 번 다시 실행하고, 또 실패하면 원인을 확인합니다."]
        lines += ["", *(f"- `{r.nodeid}`" for r in site_errors)]
    if fixed:
        lines += ["", "### 고쳐진 것으로 보이는 결함", "", "결함을 재현하는 테스트가 통과했습니다."]
        lines += ["", *(f"- `{r.nodeid}` ({', '.join(_bug_ids(str(r.longrepr)))})" for r in fixed)]
    if reproduced:
        lines += ["", "### 재현된 알려진 결함", "", "| 번호 | 내용 |", "|---|---|"]
        lines += [f"| [{b.id}]({b.url}) | {b.title} |" for b in known_bugs.values() if b.id in reproduced]
    if not_checked := [b.id for b in known_bugs.values() if b.id not in checked]:
        lines += ["", f"이번 실행에서 확인하지 않은 알려진 결함: {', '.join(not_checked)}"]
    return "\n".join(lines) + "\n"


def _bug_ids(text: str) -> list[str]:
    return re.findall(r"BUG-\d+", text)
