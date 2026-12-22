"""API 응답 스키마.

실제 응답을 확인해서 작성했다. 검증 방식은 docs/decisions/0002-response-schema.md,
null이 오는 조건 등 확인한 동작은 docs/api-behaviors.md에 정리한다.
"""

from pydantic import BaseModel, ConfigDict, Field


class ResponseModel(BaseModel):
    """모든 응답 스키마의 공통 설정.

    - extra="forbid": 스키마에 없는 필드가 오면 실패한다.
    - strict=True: 타입을 바꿔서 통과시키지 않는다. 예: price가 "14.15"(문자열)로 오면 실패한다.
    """

    model_config = ConfigDict(extra="forbid", strict=True)


class ErrorResponse(ResponseModel):
    message: str


class Page[T](ResponseModel):
    """페이지 단위로 나뉜 목록. 담긴 항목이 없으면 from과 to가 null이다."""

    current_page: int
    data: list[T]
    from_: int | None = Field(alias="from")  # from은 Python 예약어
    last_page: int
    per_page: int
    to: int | None
    total: int


class Brand(ResponseModel):
    id: str
    name: str
    slug: str


class ProductImage(ResponseModel):
    id: str
    by_name: str
    by_url: str
    source_name: str
    source_url: str
    file_name: str
    title: str


class ProductBrand(ResponseModel):
    """상품에 포함된 브랜드. /brands 응답과 달리 slug가 없다."""

    id: str
    name: str


class ProductSearchCategory(ResponseModel):
    """검색 결과에 포함된 카테고리. 목록·상세와 달리 slug가 없다."""

    id: str
    name: str


class ProductCategory(ProductSearchCategory):
    slug: str


class ProductDetailCategory(ProductCategory):
    parent_id: str | None  # 최상위 카테고리는 null


class ProductSpec(ResponseModel):
    id: str
    product_id: str
    spec_name: str
    spec_value: str
    spec_unit: str | None  # 재질처럼 단위가 없는 사양은 null


class ProductBase(ResponseModel):
    """목록, 검색, 상세에 공통인 필드."""

    id: str
    name: str
    description: str | None  # 설명 없이 등록된 상품은 null
    price: float
    is_location_offer: bool
    is_rental: bool
    co2_rating: str | None  # 등급 없이 등록된 상품은 null
    in_stock: bool
    is_eco_friendly: bool
    product_image: ProductImage
    brand: ProductBrand


class ProductListItem(ProductBase):
    """GET /products의 항목."""

    category: ProductCategory


class ProductSearchItem(ProductBase):
    """GET /products/search의 항목."""

    category: ProductSearchCategory


class ProductDetail(ProductBase):
    """GET /products/{id}. 목록 항목에 specs와 category.parent_id가 더해진다."""

    category: ProductDetailCategory
    specs: list[ProductSpec]


class Address(ResponseModel):
    """가입할 때 입력하지 않은 항목은 null."""

    street: str | None
    house_number: str | None
    city: str | None
    state: str | None
    country: str | None
    postal_code: str | None


class RegisteredUser(ResponseModel):
    """POST /users/register. 필수 항목만 보냈을 때의 응답 (phone, dob는 보낸 경우에만 온다)."""

    id: str
    first_name: str
    last_name: str
    email: str
    created_at: str
    address: Address


class UserProfile(ResponseModel):
    """GET /users/me"""

    id: str
    provider: None  # 이메일로 가입한 계정은 null
    first_name: str
    last_name: str
    phone: str | None
    dob: str | None
    email: str
    totp_enabled: bool
    created_at: str
    address: Address


class LoginResponse(ResponseModel):
    """POST /users/login, GET /users/refresh"""

    access_token: str
    token_type: str
    expires_in: int


class AuthErrorResponse(ResponseModel):
    """로그인 실패 응답. 다른 API의 오류(message)와 key가 다르다."""

    error: str
