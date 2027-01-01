# 설계 결정 기록

프로젝트를 만들면서 내린 주요 결정과 그 이유를 남깁니다.
각 문서는 배경 → 결정 → 검토한 대안 → 감수하는 점 순서로 씁니다.

| 번호 | 제목 |
|---|---|
| [0001](0001-dependency-management.md) | 의존성은 pip + requirements 파일로 관리 |
| [0002](0002-response-schema.md) | 응답 스키마는 pydantic으로 엄격하게 검증 |
| [0003](0003-test-accounts.md) | 테스트마다 새 계정을 만들고 관리자 계정으로 삭제 |
| [0004](0004-allure-report.md) | 테스트 리포트는 Allure로 만들고 비밀 값은 가림 |
| [0005](0005-e2e-structure.md) | E2E 테스트의 구조와 대기 방식 |
| [0006](0006-e2e-outside-ci.md) | E2E 테스트는 GitHub Actions 밖에서 실행 |
| [0007](0007-login-state.md) | 로그인된 상태는 테스트마다 새 토큰으로 만듦 |
| [0008](0008-parallel-and-retry.md) | 병렬로 실행하고 자동 재시도는 하지 않음 |
| [0009](0009-scheduled-e2e.md) | E2E 정기 실행은 내 맥에서 |
| [0010](0010-smoke-suite.md) | 핵심 흐름은 구매를 기준으로 7개만 |
| [0011](0011-daily-api-and-public-report.md) | API 테스트는 CI에서 매일 실행하고 리포트를 공개 |
