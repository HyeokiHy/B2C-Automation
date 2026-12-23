# 실행 가이드

설치와 기본 실행 방법은 [README](../README.md#실행-방법)에 있습니다.

## 실패 원인 확인

브라우저를 보면서 실행하려면 `--headed`를 붙입니다.
실패한 테스트의 trace는 `test-results/`에 남고, `playwright show-trace <파일>`로 엽니다.

## 테스트 계정 정리

테스트가 만든 계정은 관리자 계정으로 지웁니다. `ADMIN_EMAIL`과 `ADMIN_PASSWORD`를 비워 두어도 테스트는 실행되고,
계정만 데모 데이터가 초기화될 때까지 남습니다. 주문한 계정은 관리자도 지울 수 없어 실행마다(병렬이면 프로세스마다) 1개가 남습니다.
관리자 계정이 없으면 실행 끝에 삭제하지 않는다는 경고가 나옵니다. 테스트 결과에는 영향이 없습니다.

## Allure 리포트

Node.js 22.18 이상이 필요합니다.

```bash
pytest --alluredir=allure-results --clean-alluredir
npx allure@3.34.1 awesome allure-results --single-file --group-by feature -o allure-report
```

`allure-report/index.html`을 브라우저로 열면 됩니다. 테스트마다 보낸 요청과 받은 응답을 볼 수 있습니다.

## 정적 검사

```bash
ruff check .          # lint
ruff format --check . # 포맷
mypy                  # 타입 검사
```

## E2E 정기 실행 (macOS)

맥에서 하루 한 번 E2E를 자동으로 실행하고 결과를 알림으로 받습니다. 잠자기 때문에 놓친 실행은 맥이 깨어날 때 실행됩니다.

```bash
python -m scripts.scheduled_e2e install --time 10:20   # 등록 (다시 실행하면 시각 변경)
python -m scripts.scheduled_e2e run                    # 지금 한 번 실행
python -m scripts.scheduled_e2e uninstall              # 해제
```

결과는 `reports/`에 날짜별로 저장됩니다. Allure 리포트는 `report/index.html`, 요약은 `summary.md`입니다.
리포트를 만들려면 Node.js가 필요합니다. Node.js를 나중에 설치했다면 `install`을 다시 실행해야 예약 실행에서도 찾을 수 있습니다.
macOS가 백그라운드 작업의 접근을 막는 데스크탑, 문서, 다운로드 폴더에서는 등록할 수 없습니다.
이유는 [설계 결정 0009](decisions/0009-scheduled-e2e.md)에 있습니다.
