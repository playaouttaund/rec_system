import os
import pickle
from typing import Dict, List, Set, Tuple

import numpy as np
from sqlalchemy import func

from .config import MODEL_PATH
from .database import SessionLocal
from .models import Category, Interaction, Product


class RecommendationService:
    def __init__(self) -> None:
        self.model_path = MODEL_PATH
        self.tfidf_sim_matrix = None
        self.product_id_to_idx: Dict[int, int] = {}
        self.idx_to_product_id: Dict[int, int] = {}
        self.popularity: Dict[int, float] = {}
        self.svd_model = None
        self.user_seen: Dict[int, Set[int]] = {}
        self.interaction_weights = {
            "view": 1.0,
            "like": 1.5,
            "purchase": 3.0,
        }
        self._load_artifacts()

    def _load_pickle(self, filename: str):
        path = os.path.join(self.model_path, filename)
        if not os.path.exists(path):
            return None
        with open(path, "rb") as f:
            return pickle.load(f)

    def _load_artifacts(self) -> None:
        self.popularity = self._load_pickle("popularity.pkl") or {}
        self.product_id_to_idx = self._load_pickle("product_id_to_idx.pkl") or {}
        self.idx_to_product_id = self._load_pickle("idx_to_product_id.pkl") or {}
        self.svd_model = self._load_pickle("svd_model.pkl")
        loaded_seen = self._load_pickle("user_seen.pkl") or {}
        self.user_seen = {int(uid): set(map(int, items)) for uid, items in loaded_seen.items()}
        sim_path = os.path.join(self.model_path, "tfidf_similarity.npy")
        if os.path.exists(sim_path):
            self.tfidf_sim_matrix = np.load(sim_path)

    def _all_product_ids(self) -> List[int]:
        if self.idx_to_product_id:
            return [int(pid) for pid in self.idx_to_product_id.values()]
        db = SessionLocal()
        try:
            rows = db.query(Product.id).all()
            return [int(r[0]) for r in rows]
        finally:
            db.close()

    def _user_seen_items(self, user_id: int) -> Set[int]:
        return set(self.user_seen.get(int(user_id), set()))

    @staticmethod
    def _to_items(scored: List[Tuple[int, float]], limit: int) -> List[Dict]:
        return [
            {"product_id": int(pid), "score": float(score)}
            for pid, score in scored[:limit]
        ]

    def get_recommendations_most_popular(self, user_id: int, limit: int = 10) -> List[Dict]:
        seen_items = self._user_seen_items(user_id)
        db = SessionLocal()
        try:
            purchase_rows = (
                db.query(Interaction.product_id, func.count(Interaction.id))
                .filter(Interaction.interaction_type == "purchase")
                .group_by(Interaction.product_id)
                .all()
            )
            if purchase_rows:
                scored = [(int(pid), float(cnt)) for pid, cnt in purchase_rows if int(pid) not in seen_items]
                ranked = sorted(scored, key=lambda x: x[1], reverse=True)
                return self._to_items(ranked, limit)

            view_rows = (
                db.query(Interaction.product_id, func.count(Interaction.id))
                .filter(Interaction.interaction_type == "view")
                .group_by(Interaction.product_id)
                .all()
            )
            if view_rows:
                scored = [(int(pid), float(cnt)) for pid, cnt in view_rows if int(pid) not in seen_items]
                ranked = sorted(scored, key=lambda x: x[1], reverse=True)
                return self._to_items(ranked, limit)
        finally:
            db.close()

        if not self.popularity:
            return []
        ranked = sorted(
            ((int(pid), float(score)) for pid, score in self.popularity.items() if int(pid) not in seen_items),
            key=lambda x: x[1],
            reverse=True,
        )
        return self._to_items(ranked, limit)

    def get_recommendations_content_based(self, user_id: int, limit: int = 10) -> List[Dict]:
        if self.tfidf_sim_matrix is None or not self.product_id_to_idx:
            return []

        seen_items = self._user_seen_items(user_id)
        if not seen_items:
            return self.get_recommendations_most_popular(user_id, limit)

        candidate_scores: Dict[int, float] = {}
        for seed_id in seen_items:
            seed_idx = self.product_id_to_idx.get(int(seed_id))
            if seed_idx is None:
                continue
            sims = self.tfidf_sim_matrix[seed_idx]
            top_indices = np.argsort(sims)[::-1]
            for i in top_indices:
                pid = self.idx_to_product_id.get(int(i))
                if pid is None or int(pid) in seen_items:
                    continue
                candidate_scores[int(pid)] = max(candidate_scores.get(int(pid), 0.0), float(sims[i]))

        ranked = sorted(candidate_scores.items(), key=lambda x: x[1], reverse=True)
        return self._to_items(ranked, limit)

    def get_recommendations_svd(self, user_id: int, limit: int = 10) -> List[Dict]:
        if self.svd_model is None:
            return []
        seen_items = self._user_seen_items(user_id)
        candidates = [pid for pid in self._all_product_ids() if pid not in seen_items]
        scored = [
            (int(pid), float(self.svd_model.predict(int(user_id), int(pid)).est))
            for pid in candidates
        ]
        ranked = sorted(scored, key=lambda x: x[1], reverse=True)
        return self._to_items(ranked, limit)

    def get_recommendations_hybrid(self, user_id: int, limit: int = 10) -> List[Dict]:
        seen_items = self._user_seen_items(user_id)
        if not self._all_product_ids():
            return []
        pop = {x["product_id"]: x["score"] for x in self.get_recommendations_most_popular(user_id, limit * 5)}
        cb = {x["product_id"]: x["score"] for x in self.get_recommendations_content_based(user_id, limit * 5)}
        svd = {x["product_id"]: x["score"] for x in self.get_recommendations_svd(user_id, limit * 5)}

        all_ids = (set(pop.keys()) | set(cb.keys()) | set(svd.keys())) - seen_items
        if not all_ids:
            return []

        def norm(scores: Dict[int, float]) -> Dict[int, float]:
            if not scores:
                return {}
            values = list(scores.values())
            min_v, max_v = min(values), max(values)
            if max_v - min_v < 1e-9:
                return {pid: 1.0 for pid in scores}
            return {pid: (val - min_v) / (max_v - min_v) for pid, val in scores.items()}

        pop_n = norm(pop)
        cb_n = norm(cb)
        svd_n = norm(svd)

        hybrid_scores = {}
        for pid in all_ids:
            hybrid_scores[int(pid)] = (
                0.2 * pop_n.get(int(pid), 0.0)
                + 0.4 * cb_n.get(int(pid), 0.0)
                + 0.4 * svd_n.get(int(pid), 0.0)
            )

        ranked = sorted(hybrid_scores.items(), key=lambda x: x[1], reverse=True)
        return self._to_items(ranked, limit)

    def get_weighted_recommendations(self, user_id: int, limit: int = 10) -> Tuple[List[Dict], str]:
        """Возвращает персональные рекомендации и код причины выдачи."""
        cold_start_reason = "general_for_new_user"

        def cold_start_items() -> List[Dict]:
            popular_items = self.get_recommendations_most_popular(user_id, limit)
            return [
                {
                    "product_id": int(item["product_id"]),
                    "score": float(item["score"]),
                    "explanation": "Популярно среди пользователей",
                    "signal_type": "popularity",
                }
                for item in popular_items
            ]

        if self.tfidf_sim_matrix is None or not self.product_id_to_idx:
            return cold_start_items(), cold_start_reason

        db = SessionLocal()
        try:
            rows = (
                db.query(
                    Interaction.product_id,
                    Interaction.interaction_type,
                    Interaction.timestamp,
                )
                .filter(Interaction.user_id == user_id)
                .order_by(Interaction.timestamp.desc())
                .all()
            )
        finally:
            db.close()

        if not rows:
            return cold_start_items(), cold_start_reason

        # Приоритет причины: последняя покупка, затем лайки.
        reason = "general_for_you"
        latest_purchase_pid = next((int(pid) for pid, t, _ in rows if t == "purchase"), None)
        has_like = any(t == "like" for _, t, _ in rows)
        if latest_purchase_pid is not None:
            reason = f"based_on_purchase_of_{latest_purchase_pid}"
        elif has_like:
            reason = "based_on_likes"

        user_profile: Dict[int, float] = {}
        seed_type_by_id: Dict[int, str] = {}
        seen_items: Set[int] = set()
        for product_id, interaction_type, _ in rows:
            product_id = int(product_id)
            seen_items.add(product_id)
            weight = self.interaction_weights.get(str(interaction_type), 1.0)
            if product_id not in user_profile or weight > user_profile[product_id]:
                user_profile[product_id] = float(weight)
                seed_type_by_id[product_id] = str(interaction_type)

        if not user_profile:
            return cold_start_items(), cold_start_reason

        candidate_scores: Dict[int, float] = {}
        candidate_reasons: Dict[int, Tuple[int, str, float]] = {}
        per_seed_top_k = max(limit * 5, 60)

        for seed_id, interest_weight in user_profile.items():
            idx = self.product_id_to_idx.get(seed_id)
            if idx is None:
                continue

            sims = self.tfidf_sim_matrix[idx]
            top_indices = np.argsort(sims)[::-1]
            rank = 0
            for i in top_indices:
                candidate_id = self.idx_to_product_id.get(int(i))
                if candidate_id is None or candidate_id in seen_items:
                    continue
                rank += 1
                if rank > per_seed_top_k:
                    break
                sim_score = float(sims[i])
                rank_weight = 1.0 / (1.0 + rank * 0.04)
                contribution = sim_score * interest_weight * rank_weight
                candidate_scores[int(candidate_id)] = candidate_scores.get(int(candidate_id), 0.0) + contribution

                best_reason = candidate_reasons.get(int(candidate_id))
                if best_reason is None or contribution > best_reason[2]:
                    source_type = seed_type_by_id.get(int(seed_id), "view")
                    candidate_reasons[int(candidate_id)] = (int(seed_id), source_type, float(contribution))

        if not candidate_scores:
            return cold_start_items(), cold_start_reason

        top = sorted(candidate_scores.items(), key=lambda x: x[1], reverse=True)[:limit]

        seed_ids = {seed_id for seed_id, _, _ in candidate_reasons.values()}
        seed_name_by_id: Dict[int, str] = {}
        db = SessionLocal()
        try:
            if seed_ids:
                rows = db.query(Product.id, Product.name).filter(Product.id.in_(seed_ids)).all()
                seed_name_by_id = {int(pid): str(name) for pid, name in rows}
        finally:
            db.close()

        items = []
        for pid, score in top:
            seed_info = candidate_reasons.get(int(pid))
            if seed_info:
                seed_id, source_interaction, _ = seed_info
                seed_name = seed_name_by_id.get(seed_id, f"товар #{seed_id}")
                source_map = {
                    "purchase": "покупки",
                    "like": "лайка",
                    "view": "просмотра",
                }
                source_label = source_map.get(source_interaction, "интереса")
                explanation = f"Похож на {seed_name} из вашего {source_label}"
                signal_type = source_interaction
            else:
                explanation = "Подобран по вашему профилю интересов"
                signal_type = "profile"
            items.append(
                {
                    "product_id": int(pid),
                    "score": float(score),
                    "explanation": explanation,
                    "signal_type": signal_type,
                }
            )
        return items, reason

    def get_user_history(self, user_id: int) -> List[Dict]:
        """Возвращает историю взаимодействий с именем товара и id записи."""
        db = SessionLocal()
        try:
            rows = (
                db.query(
                    Interaction.id,
                    Interaction.product_id,
                    Interaction.interaction_type,
                    Interaction.timestamp,
                    Product.name,
                )
                .join(Product, Product.id == Interaction.product_id)
                .filter(Interaction.user_id == user_id)
                .order_by(Interaction.timestamp.desc())
                .all()
            )
        finally:
            db.close()

        return [
            {
                "id": int(r[0]),
                "product_id": int(r[1]),
                "product_name": str(r[4]),
                "interaction_type": str(r[2]),
                "timestamp": r[3].isoformat() if r[3] is not None else "",
            }
            for r in rows
        ]

    def get_user_history_filtered(self, user_id: int, interaction_type: str | None = None) -> List[Dict]:
        items = self.get_user_history(user_id)
        if not interaction_type or interaction_type == "all":
            return items
        return [x for x in items if x.get("interaction_type") == interaction_type]

    def get_admin_stats(self, user_id: int | None = None) -> Dict:
        db = SessionLocal()
        try:
            query = (
                db.query(
                    Interaction.user_id,
                    Interaction.product_id,
                    Interaction.interaction_type,
                    Interaction.timestamp,
                    Product.price,
                    Product.name,
                    Category.name,
                )
                .join(Product, Product.id == Interaction.product_id)
                .join(Category, Category.id == Product.category_id)
            )
            if user_id is not None:
                query = query.filter(Interaction.user_id == user_id)
            rows = query.all()
        finally:
            db.close()

        total_views = 0
        total_likes = 0
        total_purchases = 0
        total_revenue = 0.0
        purchases_by_user: Dict[int, Dict[str, float]] = {}
        purchases_by_product: Dict[int, Dict[str, float]] = {}
        views_by_product: Dict[int, Dict[str, float]] = {}
        purchases_by_category: Dict[str, int] = {}
        interactions_by_type: Dict[str, int] = {"view": 0, "like": 0, "purchase": 0}
        activity_by_day: Dict[str, Dict[str, int]] = {}

        for user_id_row, product_id, interaction_type, timestamp, price, product_name, category_name in rows:
            if interaction_type in interactions_by_type:
                interactions_by_type[interaction_type] += 1
            day_key = timestamp.date().isoformat() if timestamp is not None else "unknown"
            day_bucket = activity_by_day.setdefault(day_key, {"view": 0, "like": 0, "purchase": 0})
            if interaction_type in day_bucket:
                day_bucket[interaction_type] += 1
            if interaction_type == "view":
                total_views += 1
                viewed_product_bucket = views_by_product.setdefault(
                    int(product_id),
                    {"view_count": 0, "product_name": str(product_name or f"#{product_id}")},
                )
                viewed_product_bucket["view_count"] += 1
                continue
            if interaction_type == "like":
                total_likes += 1
                continue
            if interaction_type != "purchase":
                continue

            total_purchases += 1
            product_price = float(price or 0.0)
            total_revenue += product_price

            user_bucket = purchases_by_user.setdefault(int(user_id_row), {"purchase_count": 0, "amount": 0.0})
            user_bucket["purchase_count"] += 1
            user_bucket["amount"] += product_price

            product_bucket = purchases_by_product.setdefault(
                int(product_id),
                {"purchase_count": 0, "amount": 0.0, "product_name": str(product_name or f"#{product_id}")},
            )
            product_bucket["purchase_count"] += 1
            product_bucket["amount"] += product_price

            normalized_category = str(category_name or "Без категории")
            purchases_by_category[normalized_category] = purchases_by_category.get(normalized_category, 0) + 1

        top_buyers = sorted(
            (
                {
                    "user_id": user_id,
                    "purchase_count": int(info["purchase_count"]),
                    "amount": round(float(info["amount"]), 2),
                }
                for user_id, info in purchases_by_user.items()
            ),
            key=lambda x: (x["amount"], x["purchase_count"]),
            reverse=True,
        )[:10]

        top_products = sorted(
            (
                {
                    "product_id": product_id,
                    "product_name": info["product_name"],
                    "purchase_count": int(info["purchase_count"]),
                    "amount": round(float(info["amount"]), 2),
                }
                for product_id, info in purchases_by_product.items()
            ),
            key=lambda x: (x["purchase_count"], x["amount"]),
            reverse=True,
        )[:10]

        category_stats = sorted(
            (
                {"category": category, "purchase_count": int(count)}
                for category, count in purchases_by_category.items()
            ),
            key=lambda x: x["purchase_count"],
            reverse=True,
        )
        top_viewed_products = sorted(
            (
                {
                    "product_id": product_id,
                    "product_name": info["product_name"],
                    "view_count": int(info["view_count"]),
                }
                for product_id, info in views_by_product.items()
            ),
            key=lambda x: x["view_count"],
            reverse=True,
        )[:10]
        activity_series = sorted(
            (
                {
                    "date": day,
                    "view": int(day_stats["view"]),
                    "like": int(day_stats["like"]),
                    "purchase": int(day_stats["purchase"]),
                }
                for day, day_stats in activity_by_day.items()
                if day != "unknown"
            ),
            key=lambda x: x["date"],
        )[-14:]

        return {
            "totals": {
                "views": int(total_views),
                "likes": int(total_likes),
                "purchases": int(total_purchases),
                "revenue": round(total_revenue, 2),
            },
            "scope": {"user_id": user_id},
            "interactions_by_type": interactions_by_type,
            "top_buyers": top_buyers,
            "top_products": top_products,
            "top_viewed_products": top_viewed_products,
            "purchases_by_category": category_stats,
            "activity_by_day": activity_series,
        }
