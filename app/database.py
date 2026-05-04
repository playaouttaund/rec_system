from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker, declarative_base, joinedload
from .config import DATABASE_URL

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_products(db: Session, skip: int = 0, limit: int = 100):
    """Возвращает список товаров с пагинацией."""
    # Локальный импорт предотвращает циклическую зависимость модулей.
    from .models import Product

    return (
        db.query(Product)
        .options(joinedload(Product.category_ref), joinedload(Product.franchise_ref))
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_product(db: Session, item_id: int):
    """Возвращает товар по id или None."""
    from .models import Product

    return db.query(Product).filter(Product.id == item_id).first()


def get_users(db: Session):
    """Возвращает пользователей в порядке возрастания id."""
    from .models import User

    return db.query(User).order_by(User.id.asc()).all()


def get_user_history(db: Session, user_id: int):
    """Возвращает историю взаимодействий пользователя, newest-first."""
    from .models import Interaction

    return (
        db.query(Interaction)
        .filter(Interaction.user_id == user_id)
        .order_by(Interaction.timestamp.desc())
        .all()
    )


def delete_interaction_by_id(db: Session, interaction_id: int) -> bool:
    """Удаляет взаимодействие по id и возвращает признак удаления."""
    from .models import Interaction

    row = db.query(Interaction).filter(Interaction.id == interaction_id).first()
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True


def delete_user_history(db: Session, user_id: int) -> int:
    """Удаляет всю историю пользователя и возвращает число удаленных строк."""
    from .models import Interaction

    deleted_count = db.query(Interaction).filter(Interaction.user_id == user_id).delete(synchronize_session=False)
    db.commit()
    return int(deleted_count)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
