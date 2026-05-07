from pydantic import BaseModel, Field
from typing import List


class LoginRequest(BaseModel):
    username: str
    password: str


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=6, max_length=128)


class LoginResponse(BaseModel):
    token: str
    role: str
    user_id: int | None = None
    display_name: str


class RegisterResponse(BaseModel):
    message: str
    user_id: int
    username: str


class AdminStatsResponse(BaseModel):
    totals: dict
    scope: dict
    interactions_by_type: dict
    top_buyers: List[dict]
    top_products: List[dict]
    top_viewed_products: List[dict]
    purchases_by_category: List[dict]
    activity_by_day: List[dict]


class RecommendationItem(BaseModel):
    product_id: int
    score: float
    explanation: str
    signal_type: str


class RecommendationsResponse(BaseModel):
    user_id: int
    items: List[RecommendationItem]
    reason: str


class ProductInfo(BaseModel):
    id: int
    name: str
    description: str | None = None
    category: str
    franchise: str
    price: float

    class Config:
        from_attributes = True


class UserInfo(BaseModel):
    id: int
    username: str
    role: str

    class Config:
        from_attributes = True


class InteractionCreate(BaseModel):
    user_id: int
    product_id: int
    interaction_type: str = Field(pattern="^(view|purchase|like)$")


class MessageResponse(BaseModel):
    message: str


class HistoryInteractionItem(BaseModel):
    id: int
    product_id: int
    product_name: str
    interaction_type: str
    timestamp: str


class UserHistoryResponse(BaseModel):
    user_id: int
    items: List[HistoryInteractionItem]
