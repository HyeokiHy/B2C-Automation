"""상품 목록 API 호출."""

from toolshop.api import ApiClient
from toolshop.schemas import Page, ProductBase, ProductListItem

ProductPage = Page[ProductListItem]


def get_page[T: ProductBase](api: ApiClient, path: str, schema: type[Page[T]], **params: str | int) -> Page[T]:
    res = api.get(path, params=params)
    assert res.status == 200, res.text()
    return schema.model_validate(res.json())


def get_all[T: ProductBase](api: ApiClient, path: str, schema: type[Page[T]], **params: str | int) -> list[T]:
    """마지막 페이지까지 모두 모은 목록."""
    first = get_page(api, path, schema, **params)
    items = first.data
    for number in range(2, first.last_page + 1):
        items += get_page(api, path, schema, **params, page=number).data
    return items
