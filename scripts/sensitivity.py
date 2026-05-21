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
STEP = 0.1


def precision_at_k(recommended, relevant, k=10):
    rec_k = recommended[:k]
    if not rec_k:
        return 0.0
    hits = len(set(rec_k).intersection(relevant))
    return hits / len(rec_k)


def get_test_data():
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

    data.sort_values("timestamp", inplace=True)
    data["is_relevant"] = data["interaction_type"].eq("purchase")

    train_parts, test_parts = [], []
    for uid, grp in data.groupby("user_id"):
        split_idx = int(len(grp) * 0.8)
        train_parts.append(grp.iloc[:split_idx] if split_idx > 0 else grp.iloc[:0])
        test_parts.append(grp.iloc[split_idx:])

    train_df = pd.concat(train_parts, ignore_index=True)
    test_df = pd.concat(test_parts, ignore_index=True)

    test_truth = defaultdict(set)
    for _, row in test_df[test_df["is_relevant"]].iterrows():
        test_truth[int(row["user_id"])].add(int(row["product_id"]))

    train_user_seen = (
        train_df.groupby("user_id")["product_id"].apply(lambda s: set(map(int, s))).to_dict()
        if not train_df.empty else {}
    )

    users = sorted(uid for uid, relevant in test_truth.items() if relevant)
    return test_truth, train_user_seen, users


def precompute_sub_recs(service, users, limit=50):
    pop_recs, cb_recs, svd_recs = {}, {}, {}
    for uid in users:
        pop_recs[uid] = {x["product_id"]: x["score"] for x in service.get_recommendations_most_popular(uid, limit)}
        cb_recs[uid] = {x["product_id"]: x["score"] for x in service.get_recommendations_content_based(uid, limit)}
        svd_recs[uid] = {x["product_id"]: x["score"] for x in service.get_recommendations_svd(uid, limit)}
    return pop_recs, cb_recs, svd_recs


def norm(scores):
    if not scores:
        return {}
    values = list(scores.values())
    min_v, max_v = min(values), max(values)
    if max_v - min_v < 1e-9:
        return {pid: 1.0 for pid in scores}
    return {pid: (val - min_v) / (max_v - min_v) for pid, val in scores.items()}


def evaluate_hybrid_weighted(pop_recs, cb_recs, svd_recs, test_truth, users, a, b, y, k=10):
    a, b, y = float(a), float(b), float(y)
    precisions = []

    for uid in users:
        pop_n = norm(pop_recs.get(uid, {}))
        cb_n = norm(cb_recs.get(uid, {}))
        svd_n = norm(svd_recs.get(uid, {}))

        all_ids = set(pop_n.keys()) | set(cb_n.keys()) | set(svd_n.keys())
        if not all_ids:
            precisions.append(0.0)
            continue

        hybrid_scores = {}
        for pid in all_ids:
            hybrid_scores[pid] = a * svd_n.get(pid, 0.0) + b * cb_n.get(pid, 0.0) + y * pop_n.get(pid, 0.0)

        ranked = sorted(hybrid_scores.items(), key=lambda x: x[1], reverse=True)
        rec_ids = [pid for pid, _ in ranked[:k]]
        precisions.append(precision_at_k(rec_ids, test_truth.get(uid, set()), k))

    return float(np.mean(precisions)) if precisions else 0.0


def main():
    print("Loading test data...")
    test_truth, train_user_seen, users = get_test_data()
    print(f"Users with test purchases: {len(users)}")

    service = RecommendationService()
    service.user_seen = train_user_seen

    print("Precomputing sub-model recommendations (50 per user)...")
    pop_recs, cb_recs, svd_recs = precompute_sub_recs(service, users, limit=50)

    step = STEP
    values = np.round(np.arange(0, 1 + step, step), 2)
    results = []

    print(f"\nПеребор весов a (SVD), b (CB), y (POP) с шагом {step} (a+b+y=1):")
    print("-" * 55)

    for a in values:
        for b in values:
            y = round(1 - a - b, 2)
            if y < 0 or y > 1:
                continue
            p = evaluate_hybrid_weighted(pop_recs, cb_recs, svd_recs, test_truth, users, a, b, y, K)
            results.append({"a_svd": a, "b_cb": b, "y_pop": y, "precision@10": p})
            print(f"  a={a:.1f}  b={b:.1f}  y={y:.1f}  ->  Precision@{K}={p:.4f}")

    df = pd.DataFrame(results)

    best = df.loc[df["precision@10"].idxmax()]
    print("\n" + "=" * 55)
    print(f"Лучшая комбинация: a={best['a_svd']:.1f}, b={best['b_cb']:.1f}, y={best['y_pop']:.1f}")
    print(f"Precision@{K} = {best['precision@10']:.4f}")
    print("=" * 55)

    # --- Plot: simplex heatmap ---
    pivot = df.pivot_table(index="b_cb", columns="a_svd", values="precision@10", aggfunc="mean")
    fig, ax = plt.subplots(figsize=(10, 8))

    nrows, ncols = pivot.shape
    x_edges = np.linspace(pivot.columns[0], pivot.columns[-1], ncols + 1)
    y_edges = np.linspace(pivot.index[0], pivot.index[-1], nrows + 1)
    x_centers = (x_edges[:-1] + x_edges[1:]) / 2
    y_centers = (y_edges[:-1] + y_edges[1:]) / 2

    im = ax.pcolormesh(x_edges, y_edges, pivot.values, cmap="viridis", shading="flat")

    for i in range(nrows):
        for j in range(ncols):
            val = pivot.values[i, j]
            if not np.isnan(val):
                brightest = pivot.values[~np.isnan(pivot.values)].max()
                text_color = "white" if val < brightest * 0.55 else "black"
                ax.text(
                    x_centers[j], y_centers[i], f"{val:.3f}",
                    ha="center", va="center", fontsize=7, color=text_color,
                )

    ax.set_xlabel("a (вес SVD)", fontsize=12)
    ax.set_ylabel("b (вес Content-Based)", fontsize=12)
    ax.set_title(f"Precision@{K} для весов a+b+y=1\ny (вес Popularity) = 1 − a − b", fontsize=13)

    # Mark current hardcoded config
    ax.plot(0.4, 0.4, "o", color="red", markersize=10, label=f"Текущие (a=0.4, b=0.4, y=0.2)")
    # Mark best
    ax.plot(best["a_svd"], best["b_cb"], "*", color="cyan", markersize=14, label=f"Оптимум (a={best['a_svd']:.1f}, b={best['b_cb']:.1f})")

    ax.legend(fontsize=10)
    cbar = plt.colorbar(im, ax=ax, label=f"Precision@{K}")
    plt.tight_layout()

    output_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    plot_path = os.path.join(output_dir, "sensitivity_analysis.png")
    csv_path = os.path.join(output_dir, "sensitivity_results.csv")

    plt.savefig(plot_path, dpi=150)
    df.to_csv(csv_path, index=False)

    print(f"\nSaved: {plot_path}")
    print(f"Saved: {csv_path}")


if __name__ == "__main__":
    main()
