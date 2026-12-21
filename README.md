# B2C Automation

B2C 쇼핑몰 데모 사이트 [Toolshop](https://practicesoftwaretesting.com)을 대상으로 한
E2E·API 테스트 자동화 프로젝트입니다.

- 기술 스택: Python 3.12, pytest, Playwright, pydantic
- 상태: 구축 중 (현재 상품·브랜드 API 테스트까지)

## 실행 방법

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

cp .env.example .env   # 대상 주소를 바꿀 때만 수정
pytest
```

정적 검사:

```bash
ruff check .          # lint
ruff format --check . # 포맷
mypy                  # 타입 검사
```

## 폴더 구조

```
toolshop/        테스트가 함께 쓰는 공통 코드 (설정, 응답 스키마)
tests/           테스트
  conftest.py    공통 fixture
  api/           API 테스트 (브라우저 없이 실행)
docs/            확인한 API 동작, 설계 결정 기록
```

## CI

GitHub Actions에서 main push와 PR마다 정적 검사 → 테스트 순서로 실행합니다.
정적 검사가 실패하면 외부 데모 사이트로 테스트 요청을 보내지 않습니다.

## 설계 결정

주요 결정과 이유는 [docs/decisions](docs/decisions/README.md)에 정리합니다.
테스트의 근거가 된 실제 API 동작은 [docs/api-behaviors.md](docs/api-behaviors.md)에 있습니다.
