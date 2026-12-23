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


@allure.title("로그인하면 내 계정 화면으로 이동하고 메뉴에 이름이 표시됨")
@pytest.mark.smoke
def test_login_opens_account_page_and_shows_name_in_menu(page: Page, login_page: LoginPage, user: Account) -> None:
    login_page.login(user.email, user.password)

    header = Header(page)
    expect(page).to_have_url("/account")
    expect(header.user_menu).to_have_text("QA Tester")
    expect(header.sign_in).to_have_count(0)


@allure.title("입력이 잘못되면 안내를 표시하고 로그인 요청을 보내지 않음 [{param_id}]")
@pytest.mark.parametrize(
    ("email", "password", "email_error", "password_error"),
    [
        pytest.param("", "", "Email is required", "Password is required", id="empty"),
        pytest.param("abc", "ab", "Email format is invalid", "Password length is invalid", id="invalid"),
    ],
)
def test_invalid_input_shows_errors_without_sending_request(
    page: Page, login_page: LoginPage, email: str, password: str, email_error: str, password_error: str
) -> None:
    login_requests: list[Request] = []
    page.on("request", lambda r: login_requests.append(r) if r.url.endswith("/users/login") else None)

    login_page.login(email, password)

    expect(login_page.email_error).to_have_text(email_error)
    expect(login_page.password_error).to_have_text(password_error)
    assert login_requests == []


@allure.title("비밀번호가 틀린 경우와 없는 계정의 안내가 같음")
def test_wrong_password_and_unknown_account_show_same_message(page: Page, login_page: LoginPage, user: Account) -> None:
    """안내가 다르면 가입된 이메일인지 알아낼 수 있다."""
    for email in (user.email, unique_email()):
        login_page.open()
        login_page.login(email, WRONG_PASSWORD)

        expect(login_page.login_error).to_have_text("Invalid email or password")
        expect(page).to_have_url("/auth/login")


@allure.title("비밀번호를 3번 틀리면 계정이 잠겼다고 안내함")
def test_three_wrong_passwords_show_account_locked_message(login_page: LoginPage, user: Account) -> None:
    for _ in range(3):
        login_page.open()  # 앞선 시도의 안내와 섞이지 않게 화면을 새로 연다
        login_page.login(user.email, WRONG_PASSWORD)
        expect(login_page.login_error).to_have_text("Invalid email or password")

    login_page.login(user.email, user.password)

    expect(login_page.login_error).to_have_text(re.compile("^\\s*Account locked, too many failed attempts"))


@allure.title("로그아웃하면 내 계정 화면에 들어갈 수 없음")
def test_account_page_is_not_accessible_after_logout(page: Page, login_page: LoginPage, user: Account) -> None:
    login_page.login(user.email, user.password)
    expect(page).to_have_url("/account")

    header = Header(page)
    header.sign_out()
    expect(header.sign_in).to_be_visible()

    page.goto("/account")
    expect(page).to_have_url("/auth/login")
