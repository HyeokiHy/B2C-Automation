"""주문 내역 화면: 목록과 상세

주문은 API로 만들고, 화면에 같은 내용이 나오는지 확인한다.
"""

from decimal import Decimal

import allure
import pytest
from playwright.sync_api import Page, expect

from toolshop.api import ApiClient
from toolshop.carts import add_item
from toolshop.invoices import place_order
from toolshop.pages.account_pages import InvoicePage, InvoicesPage
from toolshop.schemas import CreatedInvoice, ProductListItem
from toolshop.users import Account

pytestmark = [pytest.mark.e2e, allure.feature("주문 내역 화면")]


@pytest.fixture
def signed_in_account(customer: Account) -> Account:
    """주문한 계정은 삭제할 수 없어, 주문 전용 계정을 함께 쓴다."""
    return customer


@allure.title("주문한 내용이 주문 내역의 목록과 상세에 표시됨")
@pytest.mark.smoke
def test_order_appears_in_history_list_and_detail(
    api: ApiClient,
    signed_in_page: Page,
    token: str,
    billing: dict[str, str],
    cart_id: str,
    products_to_order: list[ProductListItem],
) -> None:
    bought = [(products_to_order[0], 2), (products_to_order[1], 1)]
    for product, quantity in bought:
        assert add_item(api, cart_id, product.id, quantity).status == 200
    res = place_order(api, token, cart_id, billing)
    assert res.status == 201, res.text()
    number = CreatedInvoice.model_validate(res.json()).invoice_number
    prices = [(Decimal(str(product.price)), quantity) for product, quantity in bought]
    total = f"{sum(price * quantity for price, quantity in prices):,.2f}"

    invoices = InvoicesPage(signed_in_page)
    invoices.open()
    expect(invoices.row(number)).to_contain_text(billing["billing_street"])
    expect(invoices.row(number)).to_contain_text(f"${total}")

    invoices.open_details(number)
    invoice = InvoicePage(signed_in_page)
    expected = {
        "invoice-number": number,
        "total": f"$ {total}",
        "street": billing["billing_street"],
        "postal_code": billing["billing_postal_code"],
        "city": billing["billing_city"],
        "state": billing["billing_state"],
        "country": billing["billing_country"],
        "payment-method": "Cash on Delivery",
    }
    for name, value in expected.items():
        expect(invoice.field(name)).to_have_value(value)
    expect(invoice.lines).to_have_count(len(bought))
    for i, (product, quantity) in enumerate(bought):
        price = Decimal(str(product.price))
        cells = [str(quantity), product.name, f"${price:,.2f}", f"${price * quantity:,.2f}"]
        expect(invoice.lines.nth(i).get_by_role("cell")).to_have_text(cells)
