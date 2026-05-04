import datetime
from sqlalchemy import Column, Integer, String, Float, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from .database import Base


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)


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
    name = Column(String, index=True)
    price = Column(Float)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=False)
    franchise_id = Column(Integer, ForeignKey("franchises.id"), nullable=False)
    category_ref = relationship("Category")
    franchise_ref = relationship("Franchise")

    @property
    def category(self) -> str:
        return self.category_ref.name if self.category_ref else ""

    @property
    def franchise(self) -> str:
        return self.franchise_ref.name if self.franchise_ref else ""


class Interaction(Base):
    __tablename__ = "interactions"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    product_id = Column(Integer, ForeignKey("products.id"))
    # Допустимые значения: view, purchase, like.
    interaction_type = Column(String)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)
