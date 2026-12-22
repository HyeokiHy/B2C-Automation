"""내 계정 화면: 프로필, 비밀번호 변경, 즐겨찾기, 로그인이 끊긴 경우"""

import base64
import json
import time

import allure
import pytest
from playwright.sync_api import Page, Request, expect

from toolshop.api import ApiClient
from toolshop.pages.account_pages import FavoritesPage, ProfilePage
from toolshop.pages.header import Header
from toolshop.pages.login_page import LoginPage
from toolshop.pages.product_page import ProductPage
from toolshop.schemas import ProductListItem
from toolshop.users import Account, bearer, generate_password, get_token

pytestmark = [pytest.mark.e2e, allure.feature("내 계정 화면")]

ADDRESS = {
    "phone": "0612345678",
    "street": "Gerritsenstraat",
    "postal_code": "1234AB",
    "city": "Oosthuizen",
    "state": "Groningen",
    "country": "NL",
}


@pytest.fixture
def profile(signed_in_page: Page, signed_in_account: Account) -> ProfilePage:
    """저장된 계정 정보까지 표시된 프로필 화면. 표시되기 전에 입력하면 나중에 온 응답이 덮어쓸 수 있다."""
    profile = ProfilePage(signed_in_page)
    profile.open()
    expect(profile.field("email")).to_have_value(signed_in_account.email)
    return profile


def test_프로필을_저장하면_새로고침해도_유지되고_메뉴의_이름도_바뀜(
    signed_in_page: Page, profile: ProfilePage, signed_in_account: Account
) -> None:
    profile.update(first_name="길동", last_name="홍", **ADDRESS)
    expect(profile.message).to_have_text("Your profile is successfully updated!")

    signed_in_page.reload()

    expected = {"first-name": "길동", "last-name": "홍", "email": signed_in_account.email} | ADDRESS
    for name, value in expected.items():
        expect(profile.field(name)).to_have_value(value)
    expect(Header(signed_in_page).user_menu).to_have_text("길동 홍")


def test_필수_항목이_비어_있으면_안내를_표시하고_저장하지_않음(signed_in_page: Page, profile: ProfilePage) -> None:
    save_requests: list[Request] = []
    signed_in_page.on("request", lambda r: save_requests.append(r) if r.method == "PUT" else None)

    profile.update(**ADDRESS | {"city": ""})

    expect(profile.message).to_have_text("Please correct the highlighted fields before saving.")
    expect(profile.field("city")).to_contain_class("is-invalid")
    expect(profile.field("street")).not_to_contain_class("is-invalid")
    assert save_requests == []


def test_비밀번호를_바꾸면_로그아웃되고_새_비밀번호로만_로그인됨(
    signed_in_page: Page, profile: ProfilePage, signed_in_account: Account
) -> None:
    new_password = generate_password()

    profile.change_password(signed_in_account.password, new_password, new_password)
    expect(profile.message).to_have_text("Your password is successfully updated!")
    # 사이트가 안내를 보여 주고 약 5초 뒤에 로그아웃한다.
    expect(signed_in_page).to_have_url("/auth/login", timeout=10_000)

    login_page = LoginPage(signed_in_page)
    login_page.login(signed_in_account.email, signed_in_account.password)
    expect(login_page.login_error).to_have_text("Invalid email or password")
    login_page.login(signed_in_account.email, new_password)
    expect(signed_in_page).to_have_url("/account")


@pytest.mark.parametrize("case", ["wrong-current", "same", "mismatch"])
def test_비밀번호_변경이_거부되면_이유를_안내하고_기존_비밀번호가_유지됨(
    api: ApiClient, profile: ProfilePage, signed_in_account: Account, case: str
) -> None:
    current, new = signed_in_account.password, generate_password()
    values, message = {
        "wrong-current": (
            ("Wrong-pass1!", new, new),
            "Your current password does not matches with the password.",  # 사이트의 문구 그대로다
        ),
        "same": ((current, current, current), "New Password cannot be same as your current password."),
        "mismatch": ((current, new, f"{new}x"), "The new password field confirmation does not match."),
    }[case]

    profile.change_password(*values)

    expect(profile.message).to_have_text(message)
    get_token(api, signed_in_account)  # 기존 비밀번호로 로그인하지 못하면 실패한다


def test_즐겨찾기에_추가한_상품이_목록에_나오고_삭제하면_없어짐(
    signed_in_page: Page, products: list[ProductListItem]
) -> None:
    product_page = ProductPage(signed_in_page)
    for product in products[:2]:
        product_page.open(product.id)
        product_page.add_to_favorites()
        expect(product_page.notification).to_have_text("Product added to your favorites list.")

    removed, kept = products[:2]
    favorites = FavoritesPage(signed_in_page)
    favorites.open()
    expect(favorites.names).to_have_count(2)
    for product in (removed, kept):
        expect(favorites.names.get_by_text(product.name, exact=True)).to_be_visible()

    favorites.remove(removed.name)
    expect(favorites.names).to_have_text([kept.name])

    favorites.remove(kept.name)
    expect(favorites.empty_message).to_be_visible()


def expire_login(page: Page, token: str) -> None:
    """열어 둔 화면의 토큰을 만료된 것으로 바꾼다.

    300초를 기다리지 않으려고 토큰의 만료 시각(exp)만 과거로 고친다. 서명이 맞지 않게 되지만,
    실제로 만료된 토큰과 마찬가지로 API는 401로 거부하고 화면은 만료 시각을 보고 판단한다.
    """
    header, payload, signature = token.split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    claims["exp"] = int(time.time()) - 60
    expired = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    with allure.step("로그인 만료"):
        page.evaluate("token => localStorage.setItem('auth-token', token)", f"{header}.{expired}.{signature}")


def test_로그인이_만료된_뒤_내_계정_화면을_열면_로그인_화면으로_이동함(
    signed_in_page: Page, profile: ProfilePage, token: str
) -> None:
    expire_login(signed_in_page, token)

    profile.open()

    expect(signed_in_page).to_have_url("/auth/login")
    expect(Header(signed_in_page).sign_in).to_be_visible()
    expect(Header(signed_in_page).user_menu).to_have_count(0)


def test_화면을_열어_둔_사이_로그인이_만료되면_저장되지_않음(
    api: ApiClient, signed_in_page: Page, profile: ProfilePage, signed_in_account: Account, token: str
) -> None:
    expire_login(signed_in_page, token)

    profile.update(first_name="길동", **ADDRESS)

    expect(profile.message).to_have_text("Unauthorized")
    saved = api.get("/users/me", headers=bearer(get_token(api, signed_in_account)))
    assert saved.status == 200, saved.text()
    assert saved.json()["first_name"] == "QA"
