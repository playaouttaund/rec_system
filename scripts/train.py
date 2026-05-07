import os
import sys
import pickle

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel
from surprise import Dataset, Reader, SVD
from sqlalchemy.orm import joinedload

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.database import SessionLocal
from app.models import Interaction, Product
from app.config import MODEL_PATH


def ensure_model_dir() -> None:
    os.makedirs(MODEL_PATH, exist_ok=True)


def build_popularity(interactions_df: pd.DataFrame) -> dict:
    if interactions_df.empty:
        return {}
    # Базовый рейтинг для cold start: количество покупок по товару.
    purchases = interactions_df[interactions_df["interaction_type"] == "purchase"]
    if not purchases.empty:
        grouped = purchases.groupby("product_id").size().astype(float)
    else:
        # Резервный рейтинг при отсутствии покупок: количество просмотров.
        views = interactions_df[interactions_df["interaction_type"] == "view"]
        grouped = views.groupby("product_id").size().astype(float) if not views.empty else pd.Series(dtype=float)
    if grouped.empty:
        return {}
    max_val = grouped.max() if len(grouped) > 0 else 1.0
    return (grouped / max_val).to_dict() if max_val > 0 else grouped.to_dict()


def build_content_features(products_df: pd.DataFrame):
    products_df = products_df.copy()
    products_df["text"] = (
        products_df["name"].fillna("") + " " +
        products_df["description"].fillna("") + " " +
        products_df["category"].fillna("") + " " +
        products_df["franchise"].fillna("")
    )
    tfidf = TfidfVectorizer(stop_words=None)
    tfidf_matrix = tfidf.fit_transform(products_df["text"])
    sim_matrix = linear_kernel(tfidf_matrix, tfidf_matrix)
    product_ids = products_df["id"].tolist()
    pid_to_idx = {pid: i for i, pid in enumerate(product_ids)}
    idx_to_pid = {i: pid for i, pid in enumerate(product_ids)}
    return sim_matrix, pid_to_idx, idx_to_pid


def build_svd(interactions_df: pd.DataFrame):
    if interactions_df.empty:
        return None
    data_df = interactions_df.copy()
    # Проекция неявных сигналов в шкалу рейтинга для CF-модели.
    data_df["implicit_rating"] = data_df["interaction_type"].map(
        {"view": 1.0, "like": 3.5, "purchase": 5.0}
    ).fillna(1.0)
    reader = Reader(rating_scale=(1, 5))
    dataset = Dataset.load_from_df(data_df[["user_id", "product_id", "implicit_rating"]], reader)
    trainset = dataset.build_full_trainset()
    model = SVD(n_factors=50, n_epochs=20, random_state=42)
    model.fit(trainset)
    return model


def main() -> None:
    print("Loading data from PostgreSQL...")
    db = SessionLocal()
    try:
        products = (
            db.query(Product)
            .options(joinedload(Product.category_ref), joinedload(Product.franchise_ref))
            .all()
        )
        interactions = db.query(Interaction).all()
    finally:
        db.close()

    products_df = pd.DataFrame([{
        "id": p.id,
        "name": p.name,
        "description": p.description,
        "category": p.category,
        "franchise": p.franchise,
        "price": p.price,
    } for p in products])
    interactions_df = pd.DataFrame([{
        "user_id": i.user_id,
        "product_id": i.product_id,
        "interaction_type": i.interaction_type,
    } for i in interactions])

    ensure_model_dir()

    print("Training MostPopular artifact...")
    popularity = build_popularity(interactions_df)
    with open(os.path.join(MODEL_PATH, "popularity.pkl"), "wb") as f:
        pickle.dump(popularity, f)

    print("Training Content-Based (TF-IDF) artifacts...")
    sim_matrix, pid_to_idx, idx_to_pid = build_content_features(products_df)
    np.save(os.path.join(MODEL_PATH, "tfidf_similarity.npy"), sim_matrix)
    with open(os.path.join(MODEL_PATH, "product_id_to_idx.pkl"), "wb") as f:
        pickle.dump(pid_to_idx, f)
    with open(os.path.join(MODEL_PATH, "idx_to_product_id.pkl"), "wb") as f:
        pickle.dump(idx_to_pid, f)

    print("Training SVD artifact...")
    svd_model = build_svd(interactions_df)
    with open(os.path.join(MODEL_PATH, "svd_model.pkl"), "wb") as f:
        pickle.dump(svd_model, f)

    user_seen = interactions_df.groupby("user_id")["product_id"].apply(set).to_dict() if not interactions_df.empty else {}
    with open(os.path.join(MODEL_PATH, "user_seen.pkl"), "wb") as f:
        pickle.dump(user_seen, f)

    print(f"Training complete. Artifacts saved to: {MODEL_PATH}")


if __name__ == "__main__":
    main()
