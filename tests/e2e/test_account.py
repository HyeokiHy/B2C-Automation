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


@allure.title("프로필을 저장하면 새로고침해도 유지되고 메뉴의 이름도 바뀜")
def test_saved_profile_persists_and_updates_menu_name(
    signed_in_page: Page, profile: ProfilePage, signed_in_account: Account
) -> None:
    profile.update(first_name="길동", last_name="홍", **ADDRESS)
    expect(profile.message).to_have_text("Your profile is successfully updated!")

    signed_in_page.reload()

    expected = {"first-name": "길동", "last-name": "홍", "email": signed_in_account.email} | ADDRESS
    for name, value in expected.items():
        expect(profile.field(name)).to_have_value(value)
    expect(Header(signed_in_page).user_menu).to_have_text("길동 홍")


@allure.title("필수 항목이 비어 있으면 안내를 표시하고 저장하지 않음")
def test_empty_required_field_shows_error_and_is_not_saved(signed_in_page: Page, profile: ProfilePage) -> None:
    save_requests: list[Request] = []
    signed_in_page.on("request", lambda r: save_requests.append(r) if r.method == "PUT" else None)

    profile.update(**ADDRESS | {"city": ""})

    expect(profile.message).to_have_text("Please correct the highlighted fields before saving.")
    expect(profile.field("city")).to_contain_class("is-invalid")
    expect(profile.field("street")).not_to_contain_class("is-invalid")
    assert save_requests == []


@allure.title("비밀번호를 바꾸면 로그아웃되고 새 비밀번호로만 로그인됨")
def test_password_change_signs_out_and_only_new_password_works(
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


@allure.title("비밀번호 변경이 거부되면 이유를 안내하고 기존 비밀번호가 유지됨 [{param_id}]")
@pytest.mark.parametrize("case", ["wrong-current", "same", "mismatch"])
def test_rejected_password_change_shows_reason_and_keeps_old_password(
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


@allure.title("즐겨찾기에 추가한 상품이 목록에 나오고 삭제하면 없어짐")
def test_favorite_can_be_added_and_removed(signed_in_page: Page, products: list[ProductListItem]) -> None:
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


@allure.title("로그인이 만료된 뒤 내 계정 화면을 열면 로그인 화면으로 이동함")
def test_expired_login_redirects_account_page_to_login(signed_in_page: Page, profile: ProfilePage, token: str) -> None:
    expire_login(signed_in_page, token)

    profile.open()

    expect(signed_in_page).to_have_url("/auth/login")
    expect(Header(signed_in_page).sign_in).to_be_visible()
    expect(Header(signed_in_page).user_menu).to_have_count(0)


@allure.title("화면을 열어 둔 사이 로그인이 만료되면 저장되지 않음")
def test_profile_is_not_saved_when_login_expires_while_page_is_open(
    api: ApiClient, signed_in_page: Page, profile: ProfilePage, signed_in_account: Account, token: str
) -> None:
    expire_login(signed_in_page, token)

    profile.update(first_name="길동", **ADDRESS)

    expect(profile.message).to_have_text("Unauthorized")
    saved = api.get("/users/me", headers=bearer(get_token(api, signed_in_account)))
    assert saved.status == 200, saved.text()
    assert saved.json()["first_name"] == "QA"
