# B2C Automation

B2C 쇼핑몰 데모 사이트 [Toolshop](https://practicesoftwaretesting.com)을 대상으로 한
E2E·API 테스트 자동화 프로젝트입니다.

- 기술 스택: Python 3.12, pytest, Playwright, pydantic, Allure
- 상태: 구축 중 (현재 API 테스트와 상품 목록·로그인·장바구니·내 계정 화면까지)

## 실행 방법

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
playwright install chromium

cp .env.example .env   # 대상 주소, 관리자 계정(선택)
pytest
```

일부만 실행할 때는 `pytest -m api`, `pytest -m e2e`를 씁니다. 브라우저를 보면서 실행하려면 `--headed`를 붙입니다.
실패한 테스트의 trace는 `test-results/`에 남고, `playwright show-trace <파일>`로 엽니다.

테스트가 만든 계정은 관리자 계정으로 지웁니다. `ADMIN_EMAIL`과 `ADMIN_PASSWORD`를 비워 두어도 테스트는 실행되고,
계정만 데모 데이터가 초기화될 때까지 남습니다. 주문한 계정은 관리자도 지울 수 없어 실행마다 1개가 남습니다.

Allure 리포트 (Node.js 22 이상 필요):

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

## 폴더 구조

```
toolshop/        테스트가 함께 쓰는 공통 코드 (설정, API client, 응답 스키마, 테스트 계정, 장바구니, 주문)
  pages/         화면별 Page Object
tests/           테스트
  conftest.py    공통 fixture
  api/           API 테스트 (브라우저 없이 실행)
  e2e/           브라우저로 실제 화면을 확인하는 테스트
  unit/          공통 코드 자체의 테스트 (비밀 값 가리기)
docs/            확인한 API·화면 동작, 알려진 결함, 설계 결정 기록
```

## CI

GitHub Actions에서 main push와 PR마다 정적 검사 → API·단위 테스트 순서로 실행합니다.
정적 검사가 실패하면 외부 데모 사이트로 테스트 요청을 보내지 않습니다.
Allure 리포트는 실행 화면의 Artifacts에서 `allure-report`로 내려받을 수 있습니다 (14일 보관).

**E2E 테스트는 CI에서 실행하지 않습니다.** 대상 사이트가 GitHub Actions의 접속을 봇 확인으로 막기 때문입니다.
PR을 올리기 전에 `pytest -m e2e`를 실행하고 결과를 PR 설명에 적습니다.
이유와 검토한 대안은 [설계 결정 0006](docs/decisions/0006-e2e-outside-ci.md)에 있습니다.

## 설계 결정

주요 결정과 이유는 [docs/decisions](docs/decisions/README.md)에 정리합니다.
테스트의 근거가 된 실제 API 동작은 [docs/api-behaviors.md](docs/api-behaviors.md)에, 화면 동작은 [docs/ui-behaviors.md](docs/ui-behaviors.md)에 있습니다.
테스트로 재현한 결함은 [docs/known-bugs.md](docs/known-bugs.md)에 있습니다.
