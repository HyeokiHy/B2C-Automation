"""맥에서 E2E 테스트를 하루 한 번 자동으로 실행한다.

python -m scripts.scheduled_e2e run        지금 한 번 실행
python -m scripts.scheduled_e2e install    매일 자동 실행 등록 (--time 10:20)
python -m scripts.scheduled_e2e uninstall  자동 실행 해제

설정 방법과 이유는 docs/decisions/0009-scheduled-e2e.md에 정리한다.
"""

import argparse
import os
import plistlib
import re
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from toolshop.config import API_URL, BASE_URL

ROOT = Path(__file__).parents[1]
REPORTS = ROOT / "reports"
KEEP_REPORTS = 14
ALLURE = "allure@3.34.1"

LABEL = "io.github.hyeokihy.b2c-automation.e2e"
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"

# 데모 데이터가 매시 정각에 초기화된다. 실행에 약 3분이 걸리므로 이 시간대에는 시작하지 않는다.
RESET_FROM_MINUTE = 52
RESET_UNTIL_MINUTE = 5


def seconds_until_safe(now: datetime) -> int:
    """데이터 초기화 시간대를 벗어날 때까지 기다릴 시간."""
    if now.minute >= RESET_FROM_MINUTE:
        minutes = 60 - now.minute + RESET_UNTIL_MINUTE
    elif now.minute < RESET_UNTIL_MINUTE:
        minutes = RESET_UNTIL_MINUTE - now.minute
    else:
        return 0
    return minutes * 60 - now.second


def wait_for_site(timeout: float = 300) -> bool:
    """사이트에 연결될 때까지 기다린다. 잠자기에서 막 깨어나면 네트워크가 아직 연결되지 않았을 수 있다."""
    hosts = {str(urlsplit(url).hostname) for url in (BASE_URL, API_URL)}
    deadline = time.monotonic() + timeout
    while True:
        try:
            for host in hosts:
                socket.create_connection((host, 443), timeout=10).close()
        except OSError:
            if time.monotonic() >= deadline:
                return False
            time.sleep(10)
        else:
            return True


def result_message(exit_code: int, output: str) -> str:
    """알림에 보여 줄 결과. output은 pytest의 출력이다."""
    if exit_code not in (0, 1):
        return f"실행하지 못했습니다 (pytest 종료 코드 {exit_code})"
    counts = {
        name: int(count) for count, name in re.findall(r"(\d+) (passed|xfailed|failed|error)", _last_line(output))
    }
    failed = counts.get("failed", 0) + counts.get("error", 0)
    return f"통과 {counts.get('passed', 0)} · 알려진 결함 {counts.get('xfailed', 0)} · 실패 {failed}"


def _last_line(text: str) -> str:
    return text.strip().splitlines()[-1] if text.strip() else ""


def remove_old_reports(reports: Path, keep: int) -> None:
    """실행 결과 폴더(예: 2026-01-31_1020)를 최근 것만 남긴다."""
    results = sorted(p for p in reports.iterdir() if p.is_dir() and re.fullmatch(r"\d{4}-\d{2}-\d{2}_\d{4}", p.name))
    for old in results[:-keep]:
        shutil.rmtree(old)


def notify(message: str) -> None:
    print(message)
    if sys.platform == "darwin":
        script = "on run argv\ndisplay notification (item 1 of argv) with title (item 2 of argv)\nend run"
        subprocess.run(["osascript", "-e", script, message, "B2C Automation E2E"], check=False)


def run() -> int:
    if wait := seconds_until_safe(datetime.now()):
        print(f"데이터 초기화 시간을 피해 {wait // 60 + 1}분 뒤에 시작합니다.")
        time.sleep(wait)
    if not wait_for_site():
        notify("사이트에 연결되지 않아 실행하지 않았습니다")
        return 1

    result = REPORTS / datetime.now().strftime("%Y-%m-%d_%H%M")
    result.mkdir(parents=True, exist_ok=True)
    allure_results = result / "allure-results"
    pytest = [sys.executable, "-m", "pytest", "-n", "4", "-m", "e2e"]
    options = [f"--alluredir={allure_results}", "--clean-alluredir", f"--output={result / 'test-results'}"]
    # CI의 Summary와 같은 요약을 파일로 남긴다. pytest는 이 환경변수가 가리키는 파일에 요약을 쓴다.
    summary = result / "summary.md"
    summary.unlink(missing_ok=True)
    env = os.environ | {"GITHUB_STEP_SUMMARY": str(summary)}

    log = result / "pytest.log"
    with log.open("w", encoding="utf-8") as file:
        exit_code = subprocess.run([*pytest, *options], cwd=ROOT, env=env, stdout=file, stderr=file).returncode

    message = result_message(exit_code, log.read_text(encoding="utf-8"))
    if problem := make_report(allure_results, result / "report"):
        message += f"\n{problem}"
    remove_old_reports(REPORTS, KEEP_REPORTS)
    notify(message)
    print(f"결과: {result}")
    return exit_code


def make_report(allure_results: Path, output: Path) -> str | None:
    """Allure 리포트를 만든다. 만들지 못하면 이유를 돌려주고, 나중에 만들 수 있게 원본 결과를 남긴다."""
    npx = shutil.which("npx")
    if npx is None:
        return "Node.js를 찾지 못해 Allure 리포트를 만들지 않았습니다"
    command = [npx, "--yes", ALLURE, "awesome", str(allure_results), "--single-file", "--group-by", "feature"]
    command += ["--report-name", "B2C Automation E2E", "-o", str(output)]
    log = output.with_name("allure.log")
    with log.open("w", encoding="utf-8") as file:
        exit_code = subprocess.run(command, cwd=ROOT, stdout=file, stderr=file, check=False).returncode
    if exit_code != 0 or not (output / "index.html").is_file():
        return f"Allure 리포트를 만들지 못했습니다 ({log.name} 확인)"
    log.unlink()
    shutil.rmtree(allure_results)  # 리포트에 모두 들어 있다
    return None


def build_plist(hour: int, minute: int) -> dict[str, object]:
    """launchd 설정. 잠자기 때문에 놓친 실행은 맥이 깨어날 때 한 번 실행된다."""
    return {
        "Label": LABEL,
        # caffeinate는 테스트가 끝날 때까지 맥이 자동으로 잠들지 않게 한다.
        "ProgramArguments": ["/usr/bin/caffeinate", "-i", sys.executable, "-m", "scripts.scheduled_e2e", "run"],
        "WorkingDirectory": str(ROOT),
        "StartCalendarInterval": {"Hour": hour, "Minute": minute},
        # launchd는 터미널의 PATH를 쓰지 않아 npx를 찾지 못한다. 등록할 때의 PATH를 저장한다.
        "EnvironmentVariables": {"PATH": os.environ.get("PATH", ""), "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"},
        "StandardOutPath": str(REPORTS / "launchd.log"),
        "StandardErrorPath": str(REPORTS / "launchd.log"),
    }


def in_protected_folder(path: Path, home: Path) -> bool:
    """macOS가 백그라운드 작업의 접근을 막는 폴더인지."""
    return any(path.is_relative_to(home / name) for name in ("Desktop", "Documents", "Downloads"))


def install(hour: int, minute: int) -> int:
    if in_protected_folder(ROOT, Path.home()):
        print(f"macOS는 데스크탑, 문서, 다운로드 폴더에 백그라운드 작업이 접근하는 것을 막습니다.\n현재 위치: {ROOT}")
        print("레포를 홈 폴더 바로 아래처럼 다른 곳으로 옮긴 뒤 가상환경을 다시 만들고 등록해 주세요.")
        return 1
    if shutil.which("npx") is None:
        print("Node.js를 찾지 못했습니다. 테스트는 실행되지만 Allure 리포트는 만들지 않습니다.")
        print("리포트도 보려면 Node.js를 설치한 뒤 이 명령을 다시 실행해 주세요.")
    REPORTS.mkdir(exist_ok=True)
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    PLIST.write_bytes(plistlib.dumps(build_plist(hour, minute)))
    _launchctl("bootout", f"{_domain()}/{LABEL}")  # 이미 등록했다면 새 설정으로 바꾼다
    for _ in range(5):
        # 해제가 끝나기 전에 등록하면 실패하므로 잠시 뒤 다시 시도한다.
        registered = _launchctl("bootstrap", _domain(), str(PLIST))
        if registered.returncode == 0:
            print(f"매일 {hour:02d}:{minute:02d}에 실행합니다. 결과는 {REPORTS}에 저장됩니다.")
            print(f"바로 시험하려면: launchctl kickstart {_domain()}/{LABEL}")
            return 0
        time.sleep(1)
    print(f"등록하지 못했습니다: {registered.stderr.strip()}")
    return 1


def uninstall() -> int:
    _launchctl("bootout", f"{_domain()}/{LABEL}")
    PLIST.unlink(missing_ok=True)
    print("자동 실행을 해제했습니다. 저장된 결과는 그대로 있습니다.")
    return 0


def _domain() -> str:
    return f"gui/{os.getuid()}"


def _launchctl(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["launchctl", *args], capture_output=True, text=True, check=False)


def _time(value: str) -> datetime:
    return datetime.strptime(value, "%H:%M")


def main() -> int:
    parser = argparse.ArgumentParser(description="E2E 테스트를 하루 한 번 자동으로 실행합니다.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("run", help="지금 한 번 실행")
    commands.add_parser("uninstall", help="자동 실행 해제")
    installer = commands.add_parser("install", help="매일 자동 실행 등록")
    installer.add_argument("--time", type=_time, default=_time("10:20"), help="실행할 시각 (기본 10:20)")
    args = parser.parse_args()

    if args.command == "run":
        return run()
    if sys.platform != "darwin":
        parser.error("자동 실행 등록과 해제는 macOS에서만 됩니다.")
    return install(args.time.hour, args.time.minute) if args.command == "install" else uninstall()


if __name__ == "__main__":
    sys.exit(main())
