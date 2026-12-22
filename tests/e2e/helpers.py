"""브라우저 테스트가 함께 쓰는 함수."""

from collections.abc import Iterator
from contextlib import contextmanager

import pytest


@contextmanager
def precondition() -> Iterator[None]:
    """알려진 결함 테스트의 준비 단계. 여기서 실패하면 결함으로 보지 않고 실제 실패로 처리한다."""
    try:
        yield
    except AssertionError as e:
        pytest.fail(f"준비 단계 실패: {e}")
