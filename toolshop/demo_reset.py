"""데모 데이터 초기화 시간. 매시 정각에 계정, 장바구니, 주문이 모두 지워진다.

실행 중에 초기화되면 만들어 둔 계정과 장바구니가 사라져 401이나 404로 실패한다.
"""

from datetime import datetime

# 초기화가 끝났다고 보는 시각(분)
RESET_UNTIL_MINUTE = 5

# 정각 전에 끝내는 데 필요한 시간(분). 실제로 걸리는 시간보다 넉넉하게 잡는다.
E2E_RUN_MINUTES = 8  # 약 3분
API_RUN_MINUTES = 3  # 약 1분


def seconds_until_safe(now: datetime, run_minutes: int) -> int:
    """run_minutes 안에 끝나는 실행을 시작해도 될 때까지 기다릴 시간."""
    if now.minute >= 60 - run_minutes:
        minutes = 60 - now.minute + RESET_UNTIL_MINUTE
    elif now.minute < RESET_UNTIL_MINUTE:
        minutes = RESET_UNTIL_MINUTE - now.minute
    else:
        return 0
    return minutes * 60 - now.second


def crossed_reset(started: datetime, finished: datetime) -> bool:
    """실행하는 동안 정각이 지났는지."""
    return finished >= started and (started.date(), started.hour) != (finished.date(), finished.hour)
