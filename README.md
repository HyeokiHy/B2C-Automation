# B2C Automation

[![Tests](https://github.com/HyeokiHy/B2C-Automation/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/HyeokiHy/B2C-Automation/actions/workflows/tests.yml)

B2C 쇼핑몰 데모 사이트 [Toolshop](https://practicesoftwaretesting.com)의 화면과 API를 함께 검증하는 테스트 자동화 프로젝트입니다.
상품을 찾아 주문하고 주문 내역을 확인하기까지의 흐름을 테스트하며, 지금까지 **결함 16건**을 찾아 테스트로 재현했습니다.

- **테스트:** E2E 62개, API 69개, 공통 코드의 단위 테스트 37개
- **최신 결과:** [API 테스트 리포트](https://hyeokihy.github.io/B2C-Automation/) (매일 갱신)
- **기술 스택:** Python 3.12, pytest, Playwright, pydantic, Allure, GitHub Actions

Toolshop의 개발사(Testsmith)와 관계없는 개인 학습 프로젝트입니다. 공개된 데모 사이트에 요청을 보내며, Toolshop의 소스 코드는 포함하지 않습니다.

## 찾은 결함

사용자에게 영향이 큰 5건입니다. 나머지와 재현 방법, 결함으로 본 근거는 [알려진 결함](docs/known-bugs.md)에 있습니다.

| 번호 | 결함 | 영향 |
|---|---|---|
| [BUG-011](docs/known-bugs.md#bug-011-주문-확정을-두-번-누르면-주문이-두-건-생김) | 주문 확정을 더블클릭하면 주문이 두 건 생김 | 화면은 한 건만 안내해 사용자가 두 번 주문된 것을 모름 |
| [BUG-012](docs/known-bugs.md#bug-012-결제-수단을-바꿔도-결제-확인-결과가-남음) | 결제 수단을 바꿔도 이전 결제 확인 결과가 남음 | 확인하지 않은 결제 수단으로 주문됨 |
| [BUG-015](docs/known-bugs.md#bug-015-저장한-주소가-우편번호-조회-결과로-바뀜) | 저장한 주소가 우편번호 조회 결과로 바뀜 | 알아채지 못하면 다른 주소로 주문됨 |
| [BUG-005](docs/known-bugs.md#bug-005-거부된-주문이-금액-없는-송장을-남김) | 거부된 주문이 금액 없는 송장을 남김 | 실패한 주문이 사용자의 주문 내역에 보임 |
| [BUG-003](docs/known-bugs.md#bug-003-품절-상품이-장바구니에-담김) | 품절 상품이 API로는 장바구니에 담기고 주문됨 | 화면의 품절 제한이 서버에는 없음 |

결함을 재현하는 테스트는 올바른 동작을 기대하도록 작성하고 알려진 결함으로 표시합니다.
사이트가 고쳐지면 테스트가 실패해 알려 줍니다.

## 테스트 범위

| 영역 | E2E | API |
|---|---|---|
| 상품 | 목록, 정렬, 필터, 검색, 상세, 품절 표시 | 목록, 페이지, 검색, 브랜드 |
| 계정 | 로그인, 계정 잠금, 프로필, 비밀번호 변경, 즐겨찾기 | 가입, 로그인, 계정 잠금, 토큰 갱신, 로그아웃, 권한 |
| 장바구니 | 담기, 수량 변경, 삭제, 할인, 로그인 후 유지 | 담기, 수량 제한, 품절, 삭제 |
| 주문 | 주소, 결제 수단 5가지, 주문 확정, 주문 내역 | 송장 금액과 할인, 주소, 필수 항목, 다른 사용자의 접근 차단 |

## 테스트를 만든 원칙

- **추측으로 쓰지 않습니다.** 실제 사이트에서 확인한 [API 동작](docs/api-behaviors.md)과 [화면 동작](docs/ui-behaviors.md)을 근거로 작성합니다.
- **통과시키려고 테스트를 약하게 만들지 않습니다.** 실패하면 원인을 찾습니다. 결함 중 일부는 가끔 실패하는 테스트의 원인을 찾다가 발견했습니다.
- **테스트끼리 영향을 주지 않게 합니다.** 필요한 계정과 장바구니를 직접 만들어, 순서에 상관없이 동시에 실행할 수 있습니다.
- **화면의 값은 API의 값과 비교합니다.** 공용 데모라 데이터가 바뀌므로 가격이나 상품 수를 테스트에 고정하지 않습니다.

더 자세한 내용은 [테스트 설계와 검토 방법](docs/test-design.md)에 질문별로 정리했습니다.

- [구조를 어떤 근거로 정했나](docs/test-design.md#1-구조를-어떤-근거로-정했나)
- [fixture와 테스트 데이터를 왜 이렇게 나눴나](docs/test-design.md#2-fixture와-테스트-데이터를-왜-이렇게-나눴나)
- [실패가 결함인지 테스트 문제인지 어떻게 구분했나](docs/test-design.md#3-실패가-결함인지-테스트-문제인지-어떻게-구분했나)
- [AI가 만든 코드의 정확성을 어떻게 확인했나](docs/test-design.md#4-ai가-만든-코드의-정확성을-어떻게-확인했나)

기술 결정마다 검토한 대안은 [설계 결정 기록](docs/decisions/README.md)에 있습니다.

## 실행 결과

테스트마다 단계와 주고받은 요청이 Allure 리포트에 남습니다. 아래는 주문이 두 건 생기는 결함(BUG-011)을 재현한 기록입니다.

<img src="docs/images/allure-report.png" width="720" alt="Allure 리포트: 상품을 담아 결제를 확인하고 주문 확정을 두 번 누르기까지의 단계와 BUG-011 표시">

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
초기화 시간대에 시작하거나 실행 중에 정각이 지나 실패하면 콘솔에 안내가 나옵니다.

일부만 실행하기:

| 명령 | 대상 | 걸리는 시간 |
|---|---|---|
| `pytest -n 4 -m smoke` | 상품을 찾아 주문하기까지의 핵심 흐름 7개 ([고른 기준](docs/decisions/0010-smoke-suite.md)) | 약 30초 |
| `pytest -n 4 -m e2e` | 브라우저 테스트 전체 | 약 3분 |
| `pytest -n 4 -m "not e2e"` | API 테스트와 단위 테스트 | 약 30초 |

Allure 리포트, 실패 원인 확인, 맥에서 하루 한 번 자동 실행하는 방법은 [실행 가이드](docs/running.md)에 있습니다.

## CI

GitHub Actions에서 main push와 PR마다, 그리고 하루 한 번 정적 검사 → API·단위 테스트 순서로 실행합니다.
정적 검사가 실패하면 외부 데모 사이트로 테스트 요청을 보내지 않습니다.
데모 데이터가 초기화되는 정각에 걸치면 테스트 시작을 최대 8분 미룹니다.
실행 화면의 Summary에서 결과와 재현된 결함 목록을 볼 수 있습니다.
실패한 테스트는 자동으로 재시도하지 않습니다. 기준은 [설계 결정 0008](docs/decisions/0008-parallel-and-retry.md)에 있습니다.
main의 최신 Allure 리포트는 [GitHub Pages](https://hyeokihy.github.io/B2C-Automation/)에서 바로 볼 수 있습니다([설계 결정 0011](docs/decisions/0011-daily-api-and-public-report.md)).
PR의 리포트는 실행 화면의 Artifacts에서 `allure-report`로 내려받습니다 (14일 보관).

**E2E 테스트는 CI에서 실행하지 않습니다.** 대상 사이트가 GitHub Actions의 접속을 봇 확인으로 막기 때문입니다.
PR을 올리기 전에 `pytest -m e2e`를 실행하고 결과를 PR 설명에 적습니다.
이유와 검토한 대안은 [설계 결정 0006](docs/decisions/0006-e2e-outside-ci.md)에 있습니다.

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
  unit/          공통 코드 자체의 테스트 (비밀 값 가리기, 결과 요약, 정기 실행 등)
docs/            테스트 설계, 확인한 API·화면 동작, 알려진 결함, 실행 가이드, 설계 결정 기록
```

## AI 활용

이 프로젝트는 AI 코딩 도구인 Claude Code와 함께 만들었습니다.

- **직접 한 것**: 실제 사이트를 사용해 보며 결함이 생길 만한 곳을 판단하고,
  PR마다 테스트 범위와 확인할 내용을 자연어로 지시. 기술 스택과 도구, 단계별 진행 방식,
  실패한 테스트를 약하게 고쳐 통과시키지 않는다는 원칙, E2E 실행 방식 결정, 각 PR의 머지
- **AI가 한 것**: 사이트 조사, 테스트 코드와 문서 작성, 테스트 실행과 실패 원인 분석, 커밋과 PR 작성

AI가 만든 코드를 확인한 방법과 한계는 [테스트 설계와 검토 방법](docs/test-design.md#4-ai가-만든-코드의-정확성을-어떻게-확인했나)에 있습니다.
AI가 작성한 커밋에는 작성자가 Claude로 표시됩니다.

## 라이선스

이 저장소의 코드는 [MIT 라이선스](LICENSE)를 따릅니다. 테스트 대상인 Toolshop에는 별도의 라이선스가 적용됩니다.
