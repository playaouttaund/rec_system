from locust import HttpUser, task, between
import random


class RecommendationSystemUser(HttpUser):
    """Нагрузочный профиль виртуального пользователя API."""
    wait_time = between(1, 3)

    def on_start(self):
        """Инициализирует случайные идентификаторы пользователя и товара."""
        self.user_id = random.randint(1, 1000)
        self.product_id = random.randint(1, 500)

    @task(3)  # Основной профиль: запрос рекомендаций.
    def get_recommendations(self):
        """Запрашивает персональные рекомендации."""
        limit = 10
        self.client.get(
            f"/api/v1/recommendations/{self.user_id}?limit={limit}",
            name="/api/v1/recommendations/{user_id}",  # Группировка метрик Locust.
        )

    @task(1)
    def get_products(self):
        """Запрашивает страницу каталога товаров."""
        limit = 20
        offset = random.randint(0, 200)
        self.client.get(
            f"/api/v1/products?limit={limit}&offset={offset}",
            name="/api/v1/products",
        )
