import os
import sys
from collections import defaultdict

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.database import SessionLocal
from app.models import Interaction
from app.service import RecommendationService

K = 10
RESULT_PLOT = "evaluation_results.png"


def precision_recall_at_k(recommended, relevant, k=10):
    rec_k = recommended[:k]
    if not rec_k:
        return 0.0, 0.0
    hits = len(set(rec_k).intersection(relevant))
    precision = hits / len(rec_k)
    recall = hits / len(relevant) if relevant else 0.0
    return precision, recall


def evaluate_model(rec_fn, test_truth, users, k=10):
    precisions = []
    recalls = []
    catalog_coverage = set()
    total_recommended = 0

    for user_id in users:
        recs = rec_fn(user_id, k)
        rec_ids = [x["product_id"] for x in recs]
        relevant = test_truth.get(user_id, set())
        p, r = precision_recall_at_k(rec_ids, relevant, k)
        precisions.append(p)
        recalls.append(r)
        catalog_coverage.update(rec_ids)
        total_recommended += len(rec_ids)

    return {
        "precision@k": float(np.mean(precisions)) if precisions else 0.0,
        "recall@k": float(np.mean(recalls)) if recalls else 0.0,
        "coverage_count": len(catalog_coverage),
        "avg_list_len": total_recommended / len(users) if users else 0.0,
    }


def main():
    print("Loading interactions for offline evaluation...")
    db = SessionLocal()
    try:
        rows = db.query(Interaction).all()
    finally:
        db.close()

    data = pd.DataFrame([{
        "user_id": x.user_id,
        "product_id": x.product_id,
        "interaction_type": x.interaction_type,
        "timestamp": x.timestamp,
    } for x in rows])
    if data.empty:
        raise RuntimeError("No interactions found. Run scripts/populate_db.py first.")

    data.sort_values("timestamp", inplace=True)
    data["is_relevant"] = data["interaction_type"].eq("purchase")

    train_parts = []
    test_parts = []
    for uid, grp in data.groupby("user_id"):
        split_idx = int(len(grp) * 0.8)
        train_parts.append(grp.iloc[:split_idx] if split_idx > 0 else grp.iloc[:0])
        test_parts.append(grp.iloc[split_idx:])

    train_df = pd.concat(train_parts, ignore_index=True)
    test_df = pd.concat(test_parts, ignore_index=True)

    test_truth = defaultdict(set)
    for _, row in test_df[test_df["is_relevant"]].iterrows():
        test_truth[int(row["user_id"])].add(int(row["product_id"]))

    # Множество seen строится только по train-части для корректной offline-валидации.
    train_user_seen = (
        train_df.groupby("user_id")["product_id"].apply(lambda s: set(map(int, s))).to_dict()
        if not train_df.empty else {}
    )

    # Метрики рассчитываются по пользователям с релевантными событиями в test.
    users = sorted(uid for uid, relevant in test_truth.items() if relevant)
    if not users:
        raise RuntimeError("No users with relevant test interactions (purchase). Cannot compute Precision/Recall.")

    service = RecommendationService()
    service.user_seen = train_user_seen
    results = {
        "MostPopular": evaluate_model(service.get_recommendations_most_popular, test_truth, users, K),
        "ContentBased": evaluate_model(service.get_recommendations_content_based, test_truth, users, K),
        "SVD": evaluate_model(service.get_recommendations_svd, test_truth, users, K),
        "Hybrid": evaluate_model(service.get_recommendations_hybrid, test_truth, users, K),
    }

    print("\nEvaluation results:")
    for model_name, metrics in results.items():
        print(
            f"{model_name:<12} | "
            f"Precision@{K}: {metrics['precision@k']:.4f} | "
            f"Recall@{K}: {metrics['recall@k']:.4f} | "
            f"Coverage: {metrics['coverage_count']}"
        )

    models = list(results.keys())
    precision_vals = [results[m]["precision@k"] for m in models]
    recall_vals = [results[m]["recall@k"] for m in models]

    x = np.arange(len(models))
    width = 0.35
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.bar(x - width / 2, precision_vals, width, label=f"Precision@{K}")
    ax.bar(x + width / 2, recall_vals, width, label=f"Recall@{K}")
    ax.set_xticks(x)
    ax.set_xticklabels(models)
    ax.set_ylabel("Metric value")
    ax.set_title("Recommender Models Evaluation")
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.4)

    plt.tight_layout()
    plt.savefig(RESULT_PLOT, dpi=150)
    print(f"\nSaved evaluation chart to: {RESULT_PLOT}")


if __name__ == "__main__":
    main()
