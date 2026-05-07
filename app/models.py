from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.orm import relationship
from .database import Base


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False)
    __table_args__ = (
        CheckConstraint("role IN ('user', 'admin')", name="ck_users_role"),
    )


class Category(Base):
    __tablename__ = "categories"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False, index=True)


class Franchise(Base):
    __tablename__ = "franchises"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False, index=True)


class Product(Base):
    __tablename__ = "products"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text, nullable=True)
    price = Column(Numeric(10, 2), nullable=False)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=False)
    franchise_id = Column(Integer, ForeignKey("franchises.id"), nullable=False)
    category_ref = relationship("Category")
    franchise_ref = relationship("Franchise")
    __table_args__ = (
        Index("idx_products_category_id", "category_id"),
        Index("idx_products_franchise_id", "franchise_id"),
    )

    @property
    def category(self) -> str:
        return self.category_ref.name if self.category_ref else ""

    @property
    def franchise(self) -> str:
        return self.franchise_ref.name if self.franchise_ref else ""


class Interaction(Base):
    __tablename__ = "interactions"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    # Допустимые значения: view, purchase, like.
    interaction_type = Column(String(20), nullable=False)
    timestamp = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    __table_args__ = (
        CheckConstraint(
            "interaction_type IN ('view', 'like', 'purchase')",
            name="ck_interactions_type",
        ),
        Index("idx_interactions_user_id", "user_id"),
        Index("idx_interactions_product_id", "product_id"),
        Index("idx_interactions_timestamp", "timestamp"),
    )
