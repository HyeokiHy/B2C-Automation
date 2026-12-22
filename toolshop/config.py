"""실행 환경 설정.

값은 환경변수에서 읽는다. 로컬에서는 프로젝트 루트의 .env를, CI에서는 workflow의 env를 쓴다.
지정하지 않으면 공개 데모 사이트 주소를 기본값으로 쓴다.
"""

import os

from dotenv import load_dotenv

# 이미 설정된 환경변수(CI 등)가 .env보다 우선한다.
load_dotenv()


def _env(name: str, default: str) -> str:
    # 빈 문자열로 설정된 경우도 기본값을 쓴다 (.env.example을 그대로 복사하고 값을 지운 경우).
    return os.environ.get(name) or default


BASE_URL = _env("BASE_URL", "https://practicesoftwaretesting.com")
API_URL = _env("API_URL", "https://api.practicesoftwaretesting.com")

# 테스트 계정을 지울 때만 쓰는 관리자 계정. 비어 있으면 삭제를 건너뛴다.
ADMIN_EMAIL = _env("ADMIN_EMAIL", "")
ADMIN_PASSWORD = _env("ADMIN_PASSWORD", "")

# 미리 설치된 Chromium을 쓸 때만 지정한다. 비어 있으면 `playwright install`로 설치한 브라우저를 쓴다.
CHROMIUM_PATH = _env("CHROMIUM_PATH", "")
