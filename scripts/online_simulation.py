import os
import sys
from collections import defaultdict

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.database import SessionLocal
from app.models import Interaction, Product
from app.service import RecommendationService

K = 10


def load_data():
    db = SessionLocal()
    try:
        rows = db.query(Interaction).all()
        products = {p.id: float(p.price) for p in db.query(Product).all()}
    finally:
        db.close()

    data = pd.DataFrame([{
        "user_id": x.user_id,
        "product_id": x.product_id,
        "interaction_type": x.interaction_type,
        "timestamp": x.timestamp,
    } for x in rows])

    data.sort_values("timestamp", inplace=True)

    train_parts, test_parts = [], []
    for uid, grp in data.groupby("user_id"):
        split_idx = int(len(grp) * 0.8)
        train_parts.append(grp.iloc[:split_idx] if split_idx > 0 else grp.iloc[:0])
        test_parts.append(grp.iloc[split_idx:])

    train_df = pd.concat(train_parts, ignore_index=True)
    test_df = pd.concat(test_parts, ignore_index=True)

    test_purchases = defaultdict(set)
    test_purchase_prices = defaultdict(dict)
    for _, row in test_df[test_df["interaction_type"] == "purchase"].iterrows():
        uid = int(row["user_id"])
        pid = int(row["product_id"])
        test_purchases[uid].add(pid)
        test_purchase_prices[uid][pid] = products.get(pid, 0)

    train_user_seen = (
        train_df.groupby("user_id")["product_id"].apply(lambda s: set(map(int, s))).to_dict()
        if not train_df.empty else {}
    )

    users = sorted(uid for uid, relevant in test_purchases.items() if relevant)
    return test_purchases, test_purchase_prices, train_user_seen, users, products


def simulate(rec_fn, users, test_purchases, test_purchase_prices, k=10):
    total_shown = 0
    total_purchases = 0
    total_revenue = 0.0

    for uid in users:
        recs = rec_fn(uid, k)
        rec_ids = [x["product_id"] for x in recs]
        total_shown += len(rec_ids)
        purchases = set(rec_ids) & test_purchases.get(uid, set())
        total_purchases += len(purchases)
        total_revenue += sum(test_purchase_prices.get(uid, {}).get(pid, 0) for pid in purchases)

    n = len(users)
    return {
        "CR": total_purchases / total_shown if total_shown > 0 else 0.0,
        "AOV": total_revenue / total_purchases if total_purchases > 0 else 0.0,
        "RPU": total_revenue / n if n > 0 else 0.0,
        "Выручка": total_revenue,
        "Покупок": total_purchases,
        "Показов": total_shown,
    }


def money(v):
    return f"{v:,.2f} ₽"


def main():
    print("Загрузка данных...")
    test_purchases, test_purchase_prices, train_user_seen, users, products = load_data()
    print(f"Пользователей с покупками в тесте: {len(users)}")

    service = RecommendationService()
    service.user_seen = train_user_seen

    models = {
        "MostPopular": service.get_recommendations_most_popular,
        "ContentBased": service.get_recommendations_content_based,
        "SVD": service.get_recommendations_svd,
        "Hybrid": service.get_recommendations_hybrid,
    }

    results = {}
    print("\nСимуляция онлайн-взаимодействий...")
    print("=" * 75)
    print(f"{'Модель':<15} {'CR':<10} {'AOV':<16} {'RPU':<16} {'Выручка':<16} {'Покупок':<10}")
    print("-" * 75)

    for model_name, rec_fn in models.items():
        metrics = simulate(rec_fn, users, test_purchases, test_purchase_prices, K)
        results[model_name] = metrics
        print(
            f"{model_name:<15} "
            f"{metrics['CR']:<10.4f} "
            f"{money(metrics['AOV']):<16} "
            f"{money(metrics['RPU']):<16} "
            f"{money(metrics['Выручка']):<16} "
            f"{metrics['Покупок']:<10}"
        )

    print("=" * 75)

    # --- Plot ---
    model_names = list(results.keys())
    cr_vals = [results[m]["CR"] for m in model_names]
    aov_vals = [results[m]["AOV"] for m in model_names]

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    colors = ["#4e79a7", "#f28e2b", "#e15759", "#76b7b2"]

    specs = [
        (cr_vals, "Конверсия (CR)", "{:.4f}"),
        (aov_vals, "Средний чек (AOV)", "{:,.0f} ₽"),
    ]

    for ax, (vals, title, fmt) in zip(axes, specs):
        bars = ax.bar(model_names, vals, color=colors, width=0.55, edgecolor="white")
        ax.set_title(title, fontsize=13)
        ax.set_ylabel(title)
        for bar, val in zip(bars, vals):
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + max(vals) * 0.02,
                fmt.format(val),
                ha="center", va="bottom", fontsize=9,
            )
        ax.set_ylim(0, max(vals) * 1.25)

    plt.tight_layout()
    output_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    plot_path = os.path.join(output_dir, "online_simulation.png")
    plt.savefig(plot_path, dpi=150)
    print(f"\nСохранено: {plot_path}")

    # Save CSV
    rows = []
    for model_name, metrics in results.items():
        rows.append({
            "model": model_name,
            "conversion_rate": metrics["CR"],
            "average_check": metrics["AOV"],
            "revenue_per_user": metrics["RPU"],
            "total_revenue": metrics["Выручка"],
            "purchases": metrics["Покупок"],
            "impressions": metrics["Показов"],
        })
    csv_path = os.path.join(output_dir, "online_simulation_results.csv")
    pd.DataFrame(rows).to_csv(csv_path, index=False)
    print(f"Сохранено: {csv_path}")


if __name__ == "__main__":
    main()
