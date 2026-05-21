## Стек

- Backend: `FastAPI`, `SQLAlchemy`, `Pydantic`
- База данных: `PostgreSQL`
- Frontend: `frontend/index.html` (vanilla JS/HTML/CSS)
- ML-артефакты: `numpy`, `scikit-learn`, `scikit-surprise`

## Функциональность

- рекомендации товаров по истории действий пользователя;
- поддержка действий: `view`, `like`, `purchase`;
- роли и вход:
  - `admin` — админская аналитика;
  - `user` — каталог, рекомендации, история;
- пользовательский режим:
  - каталог с карточками товаров;
  - детальная карточка товара;
  - лайк/покупка из каталога и из детальной карточки;
  - история действий с фильтром (`all`, `view`, `like`, `purchase`);
  - удаление отдельного действия и полной истории;
  - блок рекомендаций со скроллом;
- админский режим:
  - KPI: просмотры, лайки, покупки, выручка;
  - графики: топ покупателей, топ покупок товаров, топ просмотров товаров, покупки по категориям, структура действий, активность по дням;
  - фильтр аналитики по пользователю (`все` или конкретный `user_id`).

## Валюта и товары

- цены в интерфейсе отображаются в рублях (`RUB`, `ru-RU`);
- сидер генерирует расширенный каталог;
- добавлены категории вроде `3D-очки`, `Наушники`, `Клавиатура`, `Настольная игра` и другие;
- добавлены дополнительные франшизы;
- ценовой диапазон генерации: `490`–`24990`.

## Структура БД (3НФ)

Таблицы:

- `users(id, username, hashed_password, role)`
- `categories(id, name)`
- `franchises(id, name)`
- `products(id, name, description, price, category_id, franchise_id)`
- `interactions(id, user_id, product_id, interaction_type, timestamp)`

Индексы:

- `idx_interactions_user_id`
- `idx_interactions_product_id`
- `idx_interactions_timestamp`
- `idx_products_category_id`
- `idx_products_franchise_id`

## API (`/api/v1`)

### Авторизация

- `POST /auth/login`
  - body: `{ "username": "...", "password": "..." }`
- `POST /auth/register`
  - body: `{ "username": "...", "password": "..." }`
  - создает пользователя с ролью `user`
  - пароль сохраняется в `users.hashed_password` (bcrypt через `passlib`)
  - админ по умолчанию: `admin / admin123`

### Пользователи и товары

- `GET /users`
- `GET /products?limit=50&offset=0`

### Взаимодействия

- `POST /interactions`
  - body: `{ "user_id": int, "product_id": int, "interaction_type": "view|like|purchase" }`
- `DELETE /interactions/{interaction_id}`

### История пользователя

- `GET /users/{user_id}/history?interaction_type=all|view|like|purchase`
- `DELETE /users/{user_id}/history`

### Рекомендации

- `GET /recommendations/{user_id}?limit=10`
- для новых пользователей (`cold start`) сервис автоматически возвращает топ популярных товаров;
- популярные товары для cold start считаются динамически из БД по количеству покупок;
- если в датасете нет покупок, используется fallback по количеству просмотров.

### Админская аналитика

- `GET /admin/stats?user_id=<optional>`
  - требует `Authorization: Bearer <token>` с ролью `admin`
  - `user_id` не передан: статистика по всем пользователям
  - `user_id` передан: статистика по конкретному пользователю

## Конфигурация

Файл `.env` в корне:

```env
DATABASE_URL="postgresql://recsys_user:StrongPass123!@localhost:5432/recsys_db"
```

## Подготовка PostgreSQL

```sql
CREATE ROLE recsys_user WITH LOGIN PASSWORD 'StrongPass123!';
CREATE DATABASE recsys_db OWNER recsys_user;
GRANT ALL PRIVILEGES ON DATABASE recsys_db TO recsys_user;
```

```sql
-- USERS
CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    hashed_password VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL CHECK (role IN ('user', 'admin'))
);

-- CATEGORIES
CREATE TABLE categories (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) UNIQUE NOT NULL
);

-- FRANCHISES
CREATE TABLE franchises (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) UNIQUE NOT NULL
);

-- PRODUCTS
CREATE TABLE products (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    price DECIMAL(10, 2) NOT NULL CHECK (price >= 0),
    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    franchise_id INTEGER REFERENCES franchises(id) ON DELETE SET NULL
);

-- INTERACTIONS
CREATE TABLE interactions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    interaction_type VARCHAR(20) NOT NULL CHECK (interaction_type IN ('view', 'like', 'purchase')),
    timestamp TIMESTAMPTZ DEFAULT NOW()
);
```

```sql
-- interactions
CREATE INDEX idx_interactions_user_id ON interactions(user_id);
CREATE INDEX idx_interactions_product_id ON interactions(product_id);
CREATE INDEX idx_interactions_timestamp ON interactions(timestamp);

-- products
CREATE INDEX idx_products_category_id ON products(category_id);
CREATE INDEX idx_products_franchise_id ON products(franchise_id);
```

Проверка подключения:

```bash
psql "postgresql://recsys_user:StrongPass123!@localhost:5432/recsys_db"
```

## Запуск

1. Установить зависимости:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2. Сгенерировать данные:

```bash
python scripts/populate_db.py
```

3. Обучить артефакты рекомендаций:

```bash
python scripts/train.py
```

4. Запустить API:

```bash
uvicorn app.main:app --reload
```

5. Открыть `frontend/index.html`.

## Получение метрик качества

Примечание по согласованности offline/online:
- `scripts/evaluate.py` сравнивает модели в offline-режиме на обученных артефактах;
- в runtime (`GET /recommendations/{user_id}`) cold start для новых пользователей считается динамически из БД (purchase -> fallback view), а не из offline-артефакта.

1. Убедиться, что данные сгенерированы и модель обучена:

```bash
python scripts/populate_db.py
python scripts/train.py
```

2. Запустить расчет метрик:

```bash
python scripts/evaluate.py
```

3. Результат:
- в консоли будут рассчитаны `Precision@10` и `Recall@10`;
- в корне проекта формируется файл `evaluation_results.png`.



## Анализ чувствительности гибридной модели (sensitivity)

Скрипт `scripts/sensitivity.py` перебирает комбинации весов гибридной модели `(a, b, y)`
с шагом 0.1 (a + b + y = 1), где:
- **a** — вес SVD (коллаборативная фильтрация);
- **b** — вес Content-Based (TF-IDF);
- **y** — вес MostPopular.

Для каждой комбинации вычисляется `Precision@10` на offline-тестовых данных.
Результат — тепловая карта зависимости метрики от соотношения весов,
позволяющая обосновать выбор коэффициентов.

Запуск:

```bash
python scripts/sensitivity.py
```

Результаты:
- `sensitivity_analysis.png` — тепловая карта;
- `sensitivity_results.csv` — таблица всех комбинаций.

## Нагрузочное тестирование (Locust, ручной запуск)

Важно: запуск и старт теста выполняются вручную через веб-интерфейс Locust.

1. Запустить API:

```bash
uvicorn app.main:app --reload
```

2. В отдельном терминале запустить Locust с автосохранением результатов:

```bash
locust -f scripts/load_test.py --host=http://127.0.0.1:8000 --csv=load_test_results
```

3. Открыть интерфейс Locust:
- [http://127.0.0.1:8089](http://127.0.0.1:8089)

4. В интерфейсе вручную указать:
- `Number of users`;
- `Spawn rate`;
- при необходимости `Run time`;
- нажать `Start swarming`.

5. После завершения прогона данные автоматически сохраняются в файлы:
- `load_test_results_stats.csv`
- `load_test_results_stats_history.csv`
- `load_test_results_failures.csv` (если были ошибки)

6. Построить график по сохраненным данным:

```bash
python scripts/plot_load_test.py
```

7. Результат:
- файл графика в корне проекта: `load_test_response_time.png`.

## Онлайн-симуляция бизнес-метрик

Скрипт `scripts/online_simulation.py` симулирует взаимодействие пользователей с рекомендациями
и оценивает бизнес-метрики для каждой модели:

- **CR (Conversion Rate)** — доля покупок среди показанных рекомендаций;
- **AOV (Average Order Value)** — средний чек покупки;

Запуск:

```bash
python scripts/online_simulation.py
```

Результаты:
- `online_simulation.png` — график сравнения CR и AOV по моделям;
- `online_simulation_results.csv` — таблица результатов.

### Результаты

| Модель        | CR     | AOV        | Выручка    |
|---------------|--------|------------|------------|
| MostPopular   | 0.0367 | 12 028 ₽   | 132 317 ₽  |
| ContentBased  | 0.0133 | 18 719 ₽   | 74 878 ₽   |
| SVD           | 0.3600 | 12 488 ₽   | 1 348 760 ₽ |
| Hybrid        | 0.2067 | 12 065 ₽   | 748 052 ₽  |

Вывод: SVD лидирует по конверсии и выручке. Гибридная модель занимает второе место,
обеспечивая баланс между точностью и覆盖 (coverage).

## Скрипты

- `scripts/populate_db.py` — генерация данных (пользователи, товары, взаимодействия);
- `scripts/train.py` — обучение артефактов;
- `scripts/evaluate.py` — расчет метрик качества;
- `scripts/sensitivity.py` — анализ чувствительности гибридной модели к весам a/b/y;
- `scripts/online_simulation.py` — онлайн-симуляция бизнес-метрик (CR, AOV);
- `scripts/load_test.py` — сценарий запросов для Locust.
