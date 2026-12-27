# Backend

Реализованный backend BMS — модульный монолит на Python, FastAPI, Pydantic, SQLAlchemy и PostgreSQL.

## Структура
- `app/api` — маршруты REST API и зависимости доступа.
- `app/core` — настройки, база данных и безопасность.
- `app/models` — SQLAlchemy-модели.
- `app/schemas` — Pydantic-контракты.
- `app/services` — применимость, поиск, сбор источников, риски, экспорт и уведомления.
- `migrations` — миграции Alembic; применённые миграции не переписывать.
- `tests` — модульные и интеграционные проверки.

## Проверки
Из каталога `backend`:
```bash
pytest -q
python -m compileall -q app migrations
```

Секреты и доступы к внешним источникам передаются только через переменные окружения. Схему базы изменять новыми миграциями Alembic, не удаляя существующие данные.
