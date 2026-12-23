# B2C Automation

B2C 쇼핑몰 데모 사이트 [Toolshop](https://practicesoftwaretesting.com)을 대상으로 한
E2E·API 테스트 자동화 프로젝트입니다.

- 기술 스택: Python 3.12, pytest, Playwright, pydantic, Allure
- 상태: 구축 중 (현재 API 테스트와 상품 목록·로그인·장바구니·내 계정·주문 과정 화면까지)

Toolshop의 개발사(Testsmith)와 관계없는 개인 학습 프로젝트입니다. 공개된 데모 사이트에 요청을 보내며, Toolshop의 소스 코드는 포함하지 않습니다.

## 실행 방법

Python 3.12 이상이 필요합니다.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
playwright install chromium

cp .env.example .env   # 대상 주소, 관리자 계정(선택)
pytest
```

`pytest -n 4`로 4개씩 동시에 실행할 수 있습니다. 데모 데이터가 매시 정각에 초기화되므로 정각을 피해 실행합니다.

일부만 실행하기:

| 명령 | 대상 | 걸리는 시간 |
|---|---|---|
| `pytest -n 4 -m smoke` | 상품을 찾아 주문하기까지의 핵심 흐름 7개 ([고른 기준](docs/decisions/0010-smoke-suite.md)) | 약 30초 |
| `pytest -n 4 -m e2e` | 브라우저 테스트 전체 | 약 3분 |
| `pytest -n 4 -m "not e2e"` | API 테스트와 단위 테스트 | 약 30초 |

브라우저를 보면서 실행하려면 `--headed`를 붙입니다.
실패한 테스트의 trace는 `test-results/`에 남고, `playwright show-trace <파일>`로 엽니다.

테스트가 만든 계정은 관리자 계정으로 지웁니다. `ADMIN_EMAIL`과 `ADMIN_PASSWORD`를 비워 두어도 테스트는 실행되고,
계정만 데모 데이터가 초기화될 때까지 남습니다. 주문한 계정은 관리자도 지울 수 없어 실행마다(병렬이면 프로세스마다) 1개가 남습니다.

Allure 리포트 (Node.js 22.18 이상 필요):

```bash
pytest --alluredir=allure-results --clean-alluredir
npx allure@3.34.1 awesome allure-results --single-file --group-by feature -o allure-report
```

`allure-report/index.html`을 브라우저로 열면 됩니다. 테스트마다 보낸 요청과 받은 응답을 볼 수 있습니다.

정적 검사:

```bash
ruff check .          # lint
ruff format --check . # 포맷
mypy                  # 타입 검사
```

### E2E 정기 실행 (macOS)

맥에서 하루 한 번 E2E를 자동으로 실행하고 결과를 알림으로 받습니다. 잠자기 때문에 놓친 실행은 맥이 깨어날 때 실행됩니다.

```bash
python -m scripts.scheduled_e2e install --time 10:20   # 등록 (다시 실행하면 시각 변경)
python -m scripts.scheduled_e2e run                    # 지금 한 번 실행
python -m scripts.scheduled_e2e uninstall              # 해제
```

결과는 `reports/`에 날짜별로 저장됩니다. Allure 리포트는 `report/index.html`, 요약은 `summary.md`입니다.
리포트를 만들려면 Node.js가 필요합니다. Node.js를 나중에 설치했다면 `install`을 다시 실행해야 예약 실행에서도 찾을 수 있습니다.
macOS가 백그라운드 작업의 접근을 막는 데스크탑, 문서, 다운로드 폴더에서는 등록할 수 없습니다.
이유는 [설계 결정 0009](docs/decisions/0009-scheduled-e2e.md)에 있습니다.

## 폴더 구조

```
toolshop/        테스트가 함께 쓰는 공통 코드 (설정, API client, 응답 스키마, 테스트 계정, 장바구니, 주문)
  pages/         화면별 Page Object
scripts/         E2E 정기 실행
tests/           테스트
  conftest.py    공통 fixture
  known_bugs.py  알려진 결함 표시 (목록은 docs/known-bugs.md)
  summary.py     CI 실행 화면에 남기는 결과 요약
  api/           API 테스트 (브라우저 없이 실행)
  e2e/           브라우저로 실제 화면을 확인하는 테스트
  unit/          공통 코드 자체의 테스트 (비밀 값 가리기)
docs/            확인한 API·화면 동작, 알려진 결함, 설계 결정 기록
```

## CI

GitHub Actions에서 main push와 PR마다 정적 검사 → API·단위 테스트 순서로 실행합니다.
정적 검사가 실패하면 외부 데모 사이트로 테스트 요청을 보내지 않습니다.
실행 화면의 Summary에서 결과와 재현된 결함 목록을 볼 수 있습니다.
실패한 테스트는 자동으로 재시도하지 않습니다. 기준은 [설계 결정 0008](docs/decisions/0008-parallel-and-retry.md)에 있습니다.
Allure 리포트는 실행 화면의 Artifacts에서 `allure-report`로 내려받을 수 있습니다 (14일 보관).

**E2E 테스트는 CI에서 실행하지 않습니다.** 대상 사이트가 GitHub Actions의 접속을 봇 확인으로 막기 때문입니다.
PR을 올리기 전에 `pytest -m e2e`를 실행하고 결과를 PR 설명에 적습니다.
이유와 검토한 대안은 [설계 결정 0006](docs/decisions/0006-e2e-outside-ci.md)에 있습니다.

## 설계 결정

주요 결정과 이유는 [docs/decisions](docs/decisions/README.md)에 정리합니다.
테스트의 근거가 된 실제 API 동작은 [docs/api-behaviors.md](docs/api-behaviors.md)에, 화면 동작은 [docs/ui-behaviors.md](docs/ui-behaviors.md)에 있습니다.
테스트로 재현한 결함은 [docs/known-bugs.md](docs/known-bugs.md)에 있습니다.

## AI 활용

이 프로젝트는 AI 코딩 도구인 Claude Code와 함께 만들었습니다.

- **직접 한 것**: 실제 사이트를 사용해 보며 결함이 생길 만한 곳을 판단하고,
  PR마다 테스트 범위와 확인할 내용을 자연어로 지시. 기술 스택과 도구, 단계별 진행 방식,
  실패한 테스트를 약하게 고쳐 통과시키지 않는다는 원칙, E2E 실행 방식 결정, 각 PR의 머지
- **AI가 한 것**: 사이트 조사, 테스트 코드와 문서 작성, 테스트 실행과 실패 원인 분석, 커밋과 PR 작성

AI가 작성한 커밋에는 작성자가 Claude로 표시됩니다.

## 라이선스

이 저장소의 코드는 [MIT 라이선스](LICENSE)를 따릅니다. 테스트 대상인 Toolshop에는 별도의 라이선스가 적용됩니다.
