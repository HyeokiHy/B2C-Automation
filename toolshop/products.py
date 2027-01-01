"""상품 목록 API 호출."""

from toolshop.api import ApiClient
from toolshop.schemas import Page, ProductBase, ProductDetail, ProductListItem

ProductPage = Page[ProductListItem]

# 장바구니에 한 개만 담을 수 있는 상품. 두 개 이상 담으면 400으로 거부된다.
SINGLE_ITEM_PRODUCT = "Thor Hammer"


def get_page[T: ProductBase](api: ApiClient, path: str, schema: type[Page[T]], **params: str | int) -> Page[T]:
    res = api.get(path, params=params)
    assert res.status == 200, f"상품 목록 조회 실패: {res.status} {res.text()}"
    return schema.model_validate(res.json())


def get_all[T: ProductBase](api: ApiClient, path: str, schema: type[Page[T]], **params: str | int) -> list[T]:
    """마지막 페이지까지 모두 모은 목록."""
    first = get_page(api, path, schema, **params)
    items = first.data
    for number in range(2, first.last_page + 1):
        items += get_page(api, path, schema, **params, page=number).data
    return items


def is_in_stock(api: ApiClient, product_id: str) -> bool:
    """상품 상세의 재고. 목록과 상세는 따로 캐시되어 잠시 다를 수 있다(docs/api-behaviors.md)."""
    res = api.get(f"/products/{product_id}")
    assert res.status == 200, f"상품 조회 실패: {res.status} {res.text()}"
    return ProductDetail.model_validate(res.json()).in_stock
