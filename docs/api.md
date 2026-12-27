# API BMS — предварительный контракт

Базовый префикс: `/api/v1`. Формат: JSON; даты ISO 8601; ошибки в едином формате. OpenAPI генерируется FastAPI. Контракт уточняется по мере реализации.

## Аутентификация
- POST /auth/login
- POST /auth/logout
- POST /auth/refresh
- GET /auth/me

## Профили бизнеса
- GET /businesses
- POST /businesses
- GET /businesses/{business_id}
- PATCH /businesses/{business_id}
- GET /businesses/{business_id}/profile
- PUT /businesses/{business_id}/profile
- GET /reference/okved
- GET /reference/regions

## Документы
- GET /documents
- GET /documents/{document_id}
- GET /documents/{document_id}/versions
- GET /documents/{document_id}/changes
- GET /documents/{document_id}/relations
- GET /documents/{document_id}/versions/{version_id}/chunks

Фильтры каталога: document_type, legal_status, topic, source_id, jurisdiction, published_from/to, effective_from/to, business_id.

## Рекомендации
- GET /businesses/{business_id}/recommendations
- GET /recommendations/{recommendation_id}
- PATCH /recommendations/{recommendation_id}/status
- POST /recommendations/{recommendation_id}/comments
- GET /recommendations/{recommendation_id}/evidence

## Уведомления и отчёты
- GET /notifications
- PATCH /notifications/{notification_id}/read
- POST /reports
- GET /reports/{report_id}
- GET /reports/{report_id}/download

## Администрирование
- GET /admin/sources
- POST /admin/sources
- PATCH /admin/sources/{source_id}
- POST /admin/sources/{source_id}/runs
- GET /admin/collection-runs
- GET /admin/review-tasks
- POST /admin/review-tasks/{task_id}/decision
- GET /admin/audit-logs

## Общие правила

- Все маршруты, кроме публичных reference/health и login, требуют аутентификации.
- Доступ к business_id проверяется на сервере для каждого запроса.
- Пагинация обязательна для коллекций; сортировка и фильтры имеют allowlist.
- PATCH изменяет только переданные поля; PUT заменяет ресурс целиком.
- Ошибки: code, message, details, request_id.
- 401 — нет аутентификации; 403 — недостаточно прав; 404 — ресурс отсутствует/недоступен; 409 — конфликт состояния; 422 — ошибка валидации; 429 — лимит запросов.
- Длительные сборы и отчёты возвращают идентификатор задания и статус, а не удерживают HTTP-запрос.
- API не возвращает секреты источников, настройки провайдера или приватные данные другого бизнеса.

## Пример рекомендации

```json
{
  "id": "uuid",
  "status": "needs_review",
  "title": "Проверить применимость изменения",
  "summary": "В документе обнаружено изменение положения, потенциально связанного с профилем бизнеса.",
  "priority": "medium",
  "applicability": {
    "result": "possible",
    "confidence": 0.72,
    "missing_factors": ["уточнить категорию работников"]
  },
  "evidence": [
    {
      "document_id": "uuid",
      "version_id": "uuid",
      "chunk_id": "uuid",
      "source_url": "https://example.gov.ru/document"
    }
  ],
  "as_of": "2026-12-27T00:00:00Z",
  "algorithm_version": "applicability-0.1"
}
```

Пример иллюстративный, не является реальным правовым выводом.


## Правила применимости и территории

- `GET /api/v1/applicability/rules` — список правил, только для администратора; включает число бизнесов с сохранёнными совпадениями.
- `POST /api/v1/applicability/rules` — создание правила; требуется CSRF и роль администратора.
- `PATCH /api/v1/applicability/rules/{id}` — изменение/отключение правила; версия увеличивается, действие записывается в аудит.
- `GET /api/v1/applicability/territories` — поиск страны, региона или муниципалитета по справочнику.
- `GET /api/v1/applicability/territories/status` — число загруженных территорий.
- `POST /api/v1/applicability/territories/sync` — загрузка ОКТМО с официальной страницы Росстата; требуется CSRF и роль администратора.
- `PATCH /api/v1/legislation/admin/documents/{id}/applicability` — классификация территории, темы, организационных форм и закона; требуется CSRF и роль администратора.

Новые пользовательские данные не раскрываются через эти административные маршруты. Лента и результаты применимости запрашиваются в контексте принадлежащего пользователю бизнеса.


## Сигналы, задачи и приглашения

- `GET /api/v1/businesses/{id}/signals` — сигналы только принадлежащего пользователю бизнеса.
- `GET /api/v1/businesses/{id}/today` — пять приоритетных действий, ближайшие сроки и состояние данных.
- `POST /api/v1/businesses/{id}/deadlines` — создать пользовательский срок; требуется CSRF.
- `PATCH /api/v1/signals/{id}/status` — изменить статус своего сигнала; для «не касается» обязательна причина и ведётся аудит.
- `GET /api/v1/auth/users` — список пользователей, только администратору.
- `POST /api/v1/auth/invitations` — одноразовая ссылка приглашения на 7 дней; требуется CSRF и роль администратора.
- `GET /api/v1/auth/invitations/{token}`, `POST /api/v1/auth/invitations/accept` — проверка и принятие приглашения.
- `POST /api/v1/auth/users/{id}/password-reset`, `GET /api/v1/auth/password-reset/{token}`, `POST /api/v1/auth/password-reset/complete` — администратор выпускает одноразовую ссылку восстановления на 1 час.
- `PATCH /api/v1/auth/users/{id}/active` — блокировка/разблокировка пользователя; при блокировке сессии отзываются.
