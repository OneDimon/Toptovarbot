from pydantic import BaseModel, Field


class CategoryItem(BaseModel):
    id: int | None = None
    category_one: str
    category_two: str
    category_three: str
    hash: str


class CategorySearchResponse(BaseModel):
    items: list[CategoryItem] = Field(default_factory=list)


class MatchedCategory(BaseModel):
    category_one: str
    category_two: str
    category_three: str


class SellerContactItem(BaseModel):
    user_id: int
    name: str | None = None
    contact: str | None = None
    location: str | None = None
    matched_categories: list[MatchedCategory] = Field(default_factory=list)


class SellersByCategoryRequest(BaseModel):
    category_one: str = ""
    category_two: str = ""
    category_three: str = ""
    buyer_id: int | None = None
    save_history: bool = False


class SellersByCategoryResponse(BaseModel):
    sellers: list[SellerContactItem] = Field(default_factory=list)
    link: str | None = None


class ContactsByLinkResponse(BaseModel):
    link: str
    category: str | None = None
    sellers: list[SellerContactItem] = Field(default_factory=list)
