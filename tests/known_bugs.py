"""알려진 결함을 재현하는 테스트에 붙이는 표시. 결함 목록의 원본은 docs/known-bugs.md다."""

import re
from collections.abc import Callable, Generator
from dataclasses import dataclass
from pathlib import Path

import allure
import pytest

DOCUMENT = Path(__file__).parents[1] / "docs" / "known-bugs.md"
DOCUMENT_URL = "https://github.com/HyeokiHy/B2C-Automation/blob/main/docs/known-bugs.md"


@dataclass(frozen=True)
class KnownBug:
    id: str
    title: str

    @property
    def url(self) -> str:
        """문서에서 이 결함을 설명하는 위치. GitHub가 제목으로 만드는 주소 규칙을 따른다."""
        heading = f"{self.id} {self.title}".lower()
        return f"{DOCUMENT_URL}#{re.sub(r'[^\w\- ]', '', heading).replace(' ', '-')}"


def parse(document: str) -> dict[str, KnownBug]:
    """'## BUG-001 제목' 형식의 제목에서 결함 목록을 만든다."""
    headings = re.findall(r"^## (BUG-\d+) (.+)$", document, flags=re.MULTILINE)
    return {bug_id: KnownBug(bug_id, title) for bug_id, title in headings}


KNOWN_BUGS = parse(DOCUMENT.read_text(encoding="utf-8"))


@pytest.hookimpl(wrapper=True)
def pytest_runtest_setup(item: pytest.Item) -> Generator[None]:
    """fixture에서 실패한 결함 테스트를 결함 재현이 아니라 실제 실패로 처리한다.

    xfail은 준비 단계의 AssertionError도 예상한 실패로 본다. 그대로 두면 사이트 장애로 상품 조회가 실패해도
    결함이 재현된 것으로 집계된다. 테스트 안의 준비 단계는 tests/e2e/helpers.py의 precondition()이 맡는다.
    """
    try:
        return (yield)
    except AssertionError as e:
        if item.get_closest_marker("xfail") is None:
            raise
        pytest.fail(f"준비 단계 실패: {e}")


def known_bug[F: Callable[..., None]](bug_id: str) -> Callable[[F], F]:
    """올바른 동작을 기대하지만 결함 때문에 실패하는 테스트.

    AssertionError로 실패하면 알려진 결함으로 처리하고, 통과하면 결함이 고쳐진 것이므로 실패로 알린다.
    """
    bug = KNOWN_BUGS[bug_id]  # 문서에 없는 번호면 테스트를 불러올 때 실패한다

    def decorate(test: F) -> F:
        xfail = pytest.mark.xfail(strict=True, raises=AssertionError, reason=f"{bug.id}: {bug.title}")
        marked: F = allure.issue(bug.url, bug.id)(xfail(test))
        return marked

    return decorate
