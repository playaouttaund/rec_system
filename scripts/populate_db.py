import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import random
import datetime
from sqlalchemy.orm import Session
from app.database import SessionLocal, engine, Base
from app.models import User, Product, Interaction, Category, Franchise
from app.security import hash_password
from tqdm import tqdm

# Константы генерации данных.
NUM_USERS = 30
NUM_PRODUCTS = 500
NUM_INTERACTIONS = 5000
FRANCHISES = [
    "Marvel",
    "Звёздные войны",
    "Гарри Поттер",
    "DC Comics",
    "Властелин колец",
    "Студия Ghibli",
    "Покемон",
    "One Piece",
    "Naruto",
    "Cyberpunk 2077",
    "The Witcher",
    "Dune",
    "Arcane",
]
CATEGORIES = [
    "Фигурка",
    "Футболка",
    "Книга",
    "Постер",
    "Кружка",
    "Худи",
    "Комикс",
    "3D-очки",
    "Рюкзак",
    "Наушники",
    "Лампа",
    "Клавиатура",
    "Коврик для мыши",
    "Набор стикеров",
    "Настольная игра",
]
ADJECTIVES = [
    "Коллекционный",
    "Лимитированный",
    "Премиум",
    "Классический",
    "Эпичный",
    "Неоновый",
    "Ультра",
    "Геймерский",
    "Ретро",
    "Подарочный",
]
DESCRIPTORS = [
    "Оригинальный мерч с детализированным дизайном и качественными материалами.",
    "Подходит для коллекции, подарка и повседневного использования.",
    "Лимитированная серия с узнаваемой символикой франшизы.",
    "Практичный аксессуар для фанатов поп-культуры и гейминга.",
]


def populate():
    print("Connecting to the database...")
    try:
        connection = engine.connect()
        connection.close()
        print("Database connection successful.")
    except Exception as e:
        print(f"Database connection failed: {e}")
        print("PostgreSQL is unavailable or DATABASE_URL configuration is invalid.")
        return

    print("Recreating tables...")
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db: Session = SessionLocal()

    print(f"Creating {NUM_USERS} new users...")
    users = [
        User(username=f"user{i}", hashed_password=hash_password(f"user{i}"), role="user")
        for i in range(1, NUM_USERS + 1)
    ]
    users.append(User(username="admin", hashed_password=hash_password("admin123"), role="admin"))
    db.bulk_save_objects(users)
    db.commit()

    print(f"Creating {NUM_PRODUCTS} new products...")
    categories = [Category(name=name) for name in CATEGORIES]
    franchises = [Franchise(name=name) for name in FRANCHISES]
    db.bulk_save_objects(categories)
    db.bulk_save_objects(franchises)
    db.commit()

    category_rows = db.query(Category).all()
    franchise_rows = db.query(Franchise).all()
    category_by_name = {c.name: c for c in category_rows}
    franchise_by_name = {f.name: f for f in franchise_rows}

    products = []
    for i in tqdm(range(1, NUM_PRODUCTS + 1), desc="Products"):
        franchise = random.choice(FRANCHISES)
        category = random.choice(CATEGORIES)
        adjective = random.choice(ADJECTIVES)
        name = f"{adjective} {category} «{franchise}» #{random.randint(1, 100)}"
        price = round(random.uniform(490, 24990), 2)
        products.append(
            Product(
                id=i,
                name=name,
                description=random.choice(DESCRIPTORS),
                price=price,
                category_id=category_by_name[category].id,
                franchise_id=franchise_by_name[franchise].id,
            )
        )
    db.bulk_save_objects(products)
    db.commit()

    print(f"Creating {NUM_INTERACTIONS} new interactions...")
    interactions_to_create = []
    for _ in tqdm(range(NUM_INTERACTIONS), desc="Interactions"):
        user_id = random.randint(1, NUM_USERS)
        product_id = random.randint(1, NUM_PRODUCTS)
        interaction_type = random.choices(["view", "purchase", "like"], weights=[0.72, 0.18, 0.10], k=1)[0]
        timestamp = datetime.datetime.utcnow() - datetime.timedelta(days=random.randint(0, 365))
        interactions_to_create.append({
            "user_id": user_id,
            "product_id": product_id,
            "interaction_type": interaction_type,
            "timestamp": timestamp
        })

    db.bulk_insert_mappings(Interaction, interactions_to_create)
    db.commit()
    db.close()
    print("Database populated successfully!")


if __name__ == "__main__":
    populate()
