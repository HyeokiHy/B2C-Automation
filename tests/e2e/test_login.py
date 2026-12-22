"""로그인 화면: 로그인, 입력 확인, 실패 안내, 로그아웃"""

import re

import allure
import pytest
from playwright.sync_api import Page, Request, expect

from toolshop.pages.header import Header
from toolshop.pages.login_page import LoginPage
from toolshop.users import Account, unique_email

pytestmark = [pytest.mark.e2e, allure.feature("로그인 화면")]

WRONG_PASSWORD = "Wrong-pass1!"


@pytest.fixture
def login_page(page: Page) -> LoginPage:
    login_page = LoginPage(page)
    login_page.open()
    return login_page


def test_로그인하면_내_계정_화면으로_이동하고_메뉴에_이름이_표시됨(
    page: Page, login_page: LoginPage, user: Account
) -> None:
    login_page.login(user.email, user.password)

    header = Header(page)
    expect(page).to_have_url("/account")
    expect(header.user_menu).to_have_text("QA Tester")
    expect(header.sign_in).to_have_count(0)


@pytest.mark.parametrize(
    ("email", "password", "email_error", "password_error"),
    [
        pytest.param("", "", "Email is required", "Password is required", id="empty"),
        pytest.param("abc", "ab", "Email format is invalid", "Password length is invalid", id="invalid"),
    ],
)
def test_입력이_잘못되면_안내를_표시하고_로그인_요청을_보내지_않음(
    page: Page, login_page: LoginPage, email: str, password: str, email_error: str, password_error: str
) -> None:
    login_requests: list[Request] = []
    page.on("request", lambda r: login_requests.append(r) if r.url.endswith("/users/login") else None)

    login_page.login(email, password)

    expect(login_page.email_error).to_have_text(email_error)
    expect(login_page.password_error).to_have_text(password_error)
    assert login_requests == []


def test_비밀번호가_틀린_경우와_없는_계정의_안내가_같음(page: Page, login_page: LoginPage, user: Account) -> None:
    """안내가 다르면 가입된 이메일인지 알아낼 수 있다."""
    for email in (user.email, unique_email()):
        login_page.open()
        login_page.login(email, WRONG_PASSWORD)

        expect(login_page.login_error).to_have_text("Invalid email or password")
        expect(page).to_have_url("/auth/login")


def test_비밀번호를_3번_틀리면_계정이_잠겼다고_안내함(login_page: LoginPage, user: Account) -> None:
    for _ in range(3):
        login_page.open()  # 앞선 시도의 안내와 섞이지 않게 화면을 새로 연다
        login_page.login(user.email, WRONG_PASSWORD)
        expect(login_page.login_error).to_have_text("Invalid email or password")

    login_page.login(user.email, user.password)

    expect(login_page.login_error).to_have_text(re.compile("^\\s*Account locked, too many failed attempts"))


def test_로그아웃하면_내_계정_화면에_들어갈_수_없음(page: Page, login_page: LoginPage, user: Account) -> None:
    login_page.login(user.email, user.password)
    expect(page).to_have_url("/account")

    header = Header(page)
    header.sign_out()
    expect(header.sign_in).to_be_visible()

    page.goto("/account")
    expect(page).to_have_url("/auth/login")
