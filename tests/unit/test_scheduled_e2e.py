"""E2E 정기 실행 스크립트. 예약 등록과 알림은 macOS 기능이라 여기서 확인하지 않는다."""

import plistlib
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import allure
import pytest

from scripts import scheduled_e2e
from scripts.scheduled_e2e import (
    build_plist,
    in_protected_folder,
    make_report,
    remove_old_reports,
    result_message,
)

pytestmark = allure.feature("테스트 도구")


@allure.title("네트워크 연결을 기다리다 초기화 시간대가 되면 끝난 뒤에 시작함")
def test_run_checks_reset_time_after_waiting_for_network(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clock = [datetime(2026, 1, 31, 10, 51)]  # 깨어났을 때는 시작해도 되는 시각
    started: list[datetime] = []

    def pass_time(seconds: float) -> bool:
        clock[0] += timedelta(seconds=seconds)
        return True

    def start_pytest(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        started.append(clock[0])
        return subprocess.CompletedProcess([], 0)

    monkeypatch.setattr(scheduled_e2e, "datetime", SimpleNamespace(now=lambda: clock[0]))
    monkeypatch.setattr(scheduled_e2e, "time", SimpleNamespace(sleep=pass_time))
    monkeypatch.setattr(scheduled_e2e, "wait_for_site", lambda: pass_time(4 * 60))
    monkeypatch.setattr(scheduled_e2e, "subprocess", SimpleNamespace(run=start_pytest))
    monkeypatch.setattr(scheduled_e2e, "make_report", lambda *args: None)
    monkeypatch.setattr(scheduled_e2e, "notify", lambda message: None)
    monkeypatch.setattr(scheduled_e2e, "REPORTS", tmp_path)

    scheduled_e2e.run()

    assert started == [datetime(2026, 1, 31, 11, 5)]


@allure.title("알림에 결과별 개수나 실행하지 못한 이유가 나옴 [{param_id}]")
@pytest.mark.parametrize(
    ("exit_code", "output", "expected"),
    [
        pytest.param(
            0, "..x\n52 passed, 9 xfailed in 168.48s (0:02:48)\n", "통과 52 · 알려진 결함 9 · 실패 0", id="passed"
        ),
        pytest.param(
            1,
            "FAILED tests/a.py::test_a - 3 passed\n== 2 failed, 48 passed, 9 xfailed, 1 error in 9.1s ==",
            "통과 48 · 알려진 결함 9 · 실패 3",
            id="failed",
        ),
        pytest.param(4, "ERROR: usage\n", "실행하지 못했습니다 (pytest 종료 코드 4)", id="not-run"),
    ],
)
def test_notification_shows_result(exit_code: int, output: str, expected: str) -> None:
    assert result_message(exit_code, output) == expected


@allure.title("오래된 결과 폴더만 지우고 다른 파일은 남김")
def test_only_old_reports_are_removed(tmp_path: Path) -> None:
    for name in ("2026-01-01_1020", "2026-01-02_1020", "2026-01-03_1020", "my-notes"):
        (tmp_path / name).mkdir()
    (tmp_path / "launchd.log").touch()

    remove_old_reports(tmp_path, keep=2)

    assert {p.name for p in tmp_path.iterdir()} == {"2026-01-02_1020", "2026-01-03_1020", "my-notes", "launchd.log"}


@allure.title("예약 설정에 지정한 시각과 실행 명령이 들어감")
def test_plist_has_time_and_command() -> None:
    plist = plistlib.loads(plistlib.dumps(build_plist(9, 40)))

    assert plist["StartCalendarInterval"] == {"Hour": 9, "Minute": 40}
    assert plist["ProgramArguments"][-3:] == ["-m", "scripts.scheduled_e2e", "run"]
    assert Path(plist["WorkingDirectory"], "scripts", "scheduled_e2e.py").is_file()


@allure.title("macOS가 접근을 막는 폴더를 구분함")
def test_protected_folders_are_detected() -> None:
    home = Path("/Users/qa")

    assert in_protected_folder(home / "Documents" / "b2c-automation", home)
    assert not in_protected_folder(home / "b2c-automation", home)


@allure.title("Allure 리포트를 만들지 못하면 이유를 알리고 원본 결과를 남김 [{param_id}]")
@pytest.mark.parametrize(
    ("npx", "expected"),
    [
        pytest.param(None, "Node.js를 찾지 못해", id="no-node"),
        pytest.param("#!/bin/sh\necho unsupported >&2\nexit 1\n", "allure.log 확인", id="command-fails"),
        pytest.param("#!/bin/sh\nexit 0\n", "allure.log 확인", id="no-file-created"),
    ],
)
def test_missing_report_is_explained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, npx: str | None, expected: str
) -> None:
    commands, results = tmp_path / "bin", tmp_path / "allure-results"
    commands.mkdir()
    results.mkdir()
    if npx:
        (commands / "npx").write_text(npx)
        (commands / "npx").chmod(0o755)
    monkeypatch.setenv("PATH", str(commands))

    problem = make_report(results, tmp_path / "report")

    assert problem
    assert expected in problem
    assert results.is_dir()
