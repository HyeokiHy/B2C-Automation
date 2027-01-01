"""API 테스트를 시작해도 될 때까지 기다린다. CI가 테스트 직전에 실행한다.

python -m scripts.wait_for_reset
"""

import time
from datetime import datetime

from toolshop.demo_reset import API_RUN_MINUTES, seconds_until_safe


def main() -> None:
    wait = seconds_until_safe(datetime.now(), API_RUN_MINUTES)
    if wait:
        print(f"데모 데이터 초기화(매시 정각)를 피해 {wait}초 기다립니다.", flush=True)
        time.sleep(wait)


if __name__ == "__main__":
    main()
