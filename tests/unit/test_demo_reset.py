"""데모 데이터 초기화 시간 계산."""

from datetime import datetime

import allure
import pytest

from toolshop.demo_reset import API_RUN_MINUTES, E2E_RUN_MINUTES, crossed_reset, seconds_until_safe

pytestmark = allure.feature("테스트 도구")


@allure.title("정각 전에 끝낼 수 없으면 초기화가 끝날 때까지 기다림 [{param_id}]")
@pytest.mark.parametrize(
    ("run_minutes", "minute", "second", "expected"),
    [
        pytest.param(E2E_RUN_MINUTES, 51, 59, 0, id="e2e-before"),
        pytest.param(E2E_RUN_MINUTES, 52, 0, 13 * 60, id="e2e-from"),
        pytest.param(API_RUN_MINUTES, 56, 59, 0, id="api-before"),
        pytest.param(API_RUN_MINUTES, 57, 0, 8 * 60, id="api-from"),
        pytest.param(API_RUN_MINUTES, 59, 30, 5 * 60 + 30, id="just-before-hour"),
        pytest.param(API_RUN_MINUTES, 0, 0, 5 * 60, id="on-the-hour"),
        pytest.param(API_RUN_MINUTES, 4, 59, 1, id="almost-safe"),
        pytest.param(API_RUN_MINUTES, 5, 0, 0, id="after"),
    ],
)
def test_wait_until_reset_is_over(run_minutes: int, minute: int, second: int, expected: int) -> None:
    assert seconds_until_safe(datetime(2026, 1, 31, 10, minute, second), run_minutes) == expected


@allure.title("실행 중에 정각이 지났는지 구분함 [{param_id}]")
@pytest.mark.parametrize(
    ("finished", "expected"),
    [
        pytest.param(datetime(2026, 1, 31, 23, 59, 59), False, id="same-hour"),
        pytest.param(datetime(2026, 2, 1, 0, 0, 0), True, id="next-hour"),
        pytest.param(datetime(2026, 2, 1, 23, 50, 0), True, id="same-hour-next-day"),
    ],
)
def test_run_crossing_the_hour_is_detected(finished: datetime, expected: bool) -> None:
    assert crossed_reset(datetime(2026, 1, 31, 23, 50), finished) == expected
