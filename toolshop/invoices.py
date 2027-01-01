"""주문(송장) API 호출."""

from playwright.sync_api import APIResponse

from toolshop.api import ApiClient
from toolshop.schemas import PostalAddress
from toolshop.users import bearer


def find_billing_address(api: ApiClient) -> dict[str, str]:
    """주문에 쓸 주소. 실제 주소라도 우편번호 조회 결과와 다르면 거부되어, 조회한 값을 쓴다."""
    res = api.get("/postcode-lookup", params={"country": "NL", "postcode": "1234AB", "house_number": "1"})
    assert res.status == 200, f"주소 조회 실패: {res.status} {res.text()}"
    address = PostalAddress.model_validate(res.json())
    return {
        "billing_street": address.street,
        "billing_city": address.city,
        "billing_state": address.state,
        "billing_country": address.country,
        "billing_postal_code": address.postcode,
    }


def place_order(api: ApiClient, token: str, cart_id: str, billing: dict[str, str], **overrides: object) -> APIResponse:
    data = billing | {"payment_method": "cash-on-delivery", "payment_details": {}, "cart_id": cart_id} | overrides
    return api.post("/invoices", headers=bearer(token), data=data)
