# Модель данных BMS

## 1. Принципы

PostgreSQL; первичные ключи UUID; время — timestamptz в UTC; внешние ключи и уникальные ограничения обязательны. История редакций и решений неизменяема. Удаление документов не должно разрушать аудит и происхождение данных. Персональные данные минимизируются.

## 2. Основные таблицы (логическая модель)

### Пользователи и бизнес
- users: id, email/login, password_hash, status, created_at.
- roles, user_roles: роли и назначение.
- businesses: id, owner_user_id, legal_form (IP/LEGAL_ENTITY), display_name, registration identifiers (только необходимые), region_id, municipality, tax_regime, employees_count/range, status.
- business_okved: business_id, okved_code_id, is_primary.
- business_attributes: дополнительные типизированные признаки профиля.
- okved_codes: код, название, версия классификатора, даты действия.
- regions: код и иерархия территории.

### Источники и документы
- legal_sources: id, name, source_type, owner, base_url, access_mode, terms_url, permitted_operations, polling_policy, enabled, last_checked_at.
- source_runs: id, source_id, started_at, finished_at, status, error_summary, metrics.
- legal_documents: id, source_id, external_id, title, document_type, issuer, adopted_at, published_at, effective_from, effective_to, jurisdiction, legal_status, canonical_url, content_hash.
- document_versions: id, document_id, version_label, captured_at, published_at, effective_from, content_hash, raw_uri, normalized_text_uri, parser_version, verification_status.
- document_chunks: id, version_id, section_path, heading, text, text_hash, ordinal.
- document_changes: id, document_id, from_version_id, to_version_id, change_type, old_chunk_id, new_chunk_id, detected_at, algorithm_version.
- document_relations: source_document_id, target_document_id, relation_type, evidence, confidence, verified_at.
- document_topics: document_id, topic_id, confidence, method_version.
- topics: id, code, name, parent_id.

### Применимость и рекомендации
- applicability_rules: id, code, version, conditions_json, explanation, active.
- applicability_assessments: id, business_id, document_change_id, result, confidence, matched_factors, excluded_factors, missing_factors, ruleset_version, model_version, assessed_at.
- impact_assessments: id, applicability_assessment_id, significance, urgency, potential_impact, confidence, rationale, methodology_version.
- recommendations: id, business_id, assessment_id, title, summary, action_text, due_date, priority, status, generated_at, reviewed_at.
- recommendation_evidence: id, recommendation_id, version_id, chunk_id, evidence_type, quote_hash, source_url.
- recommendation_events: id, recommendation_id, actor_id, old_status, new_status, comment, created_at.

### Системные сущности
- notifications: id, user_id, recommendation_id, channel, status, sent_at, deduplication_key.
- reports: id, business_id, requested_by, filters_json, file_uri, created_at, status.
- review_tasks: id, target_type, target_id, assigned_to, status, decision, notes, reviewed_at.
- audit_logs: id, actor_id, action, entity_type, entity_id, before_json, after_json, created_at, correlation_id.
- model_registry: id, provider, model_name, model_version, configuration_reference, enabled.
- algorithm_versions: id, component, version, parameters_json, released_at.
- outbox_events: id, event_type, payload, created_at, published_at.

## 3. Ключевые ограничения

- Уникальность внешнего идентификатора документа в пределах источника.
- content_hash + document_id предотвращает повторное сохранение идентичной версии.
- effective_to не может быть раньше effective_from.
- Ссылки рекомендации должны вести на конкретную версию и фрагмент.
- Нельзя обновлять текст старой версии «на месте»: создаётся новая версия.
- Любая ручная правка оценки/рекомендации создаёт audit event.
- Бизнес-данные всегда ограничиваются правами пользователя.
- Временные даты действия документа не следует смешивать с датой получения системой.

## 4. Статусы документа

Минимальный набор: draft_project, adopted, published, in_force, partially_in_force, suspended, repealed, expired, unknown. Статус вычисляется на основании источника и подтверждённых дат/сведений; неизвестное значение не подменяется предположением.

Типы материалов: normative_act, draft_act, court_decision, agency_explanation, official_notice, commentary, other. Тип и юридический статус — разные поля.

## 5. Статусы рекомендации

new, viewed, in_progress, completed, dismissed, needs_review, superseded. Переходы контролируются доменным сервисом и журналируются.

## 6. Индексы

Индексы по source_id/external_id, document_id/captured_at, effective_from, legal_status, business_id/status, recommendation priority/status, notification deduplication_key. Полнотекстовый поиск — PostgreSQL FTS на первом этапе; специализированный поисковый движок не обязателен.

## 7. Примечания к реализации

Это логическая модель, не окончательная физическая схема миграций. Перед миграциями необходимо утвердить ER-диаграмму, типы идентификаторов, стратегии хранения файлов и retention policy. Изменения схемы — только версионированными миграциями Alembic.


## 8. Фактические таблицы этапа 2

Миграция `0020_applicability_engine` добавляет:

- `territories`: иерархический справочник страны, региона и муниципалитета. Код — первичный ключ; муниципалитет ссылается на регион. Корневая запись `RU` создаётся миграцией. Региональные записи переносятся из прежней таблицы `regions`, если они там есть.
- `businesses.country_code`, `region_territory_code`, `municipality_code`: нормализованные коды для сопоставления. Старое поле `municipality` и прежнее `region_code` сохраняются для отображения и ручного сопоставления, но движок использует только новые кодовые поля.
- `legal_documents.territory_level`, `territory_code`, `topics`, `legal_forms`, `procurement_law`: область действия и признаки документа. Неопределённая территория имеет значение `unknown` и не считается совпадением.
- `procurement_profiles.participation_status`: `unknown`, `not_participating`, `planning`, `participating`. Неуказанное участие не трактуется как участие.
- `applicability_rules`: редактируемые правила с условиями профиля, включающими и исключающими терминами, весом, объяснением и версией.
- `applicability_results`: результат для пары бизнес-документ, сработавшие правила, оценка и недостающие поля.

Результаты имеют статусы `relevant`, `possible`, `not_relevant`, `insufficient_data`. При неизвестной территории документа, неизвестном обязательном признаке профиля или отсутствии требуемого кода результат не повышается до положительного совпадения.

Первая загрузка ОКТМО выполняется администратором из раздела «Справочники». До фактической загрузки каталог может содержать только корневую запись страны; пустой каталог не означает, что территория пользователя отсутствует. Старые свободные значения не удаляются и не используются для территориального сопоставления.

Результаты пересчитываются при запросе ленты бизнеса и сохраняются в `applicability_results`. Изменение правила или профиля будет учтено при следующем расчёте; отдельная очередь немедленного пересчёта — дальнейшая задача.


## 9. Сигналы, задачи и доступ пользователей

Миграция `0021_business_signals` добавляет:

- `business_deadlines`: собственные сроки и задачи конкретного бизнеса.
- `signal_scoring_config`: веса формулы значимости и уверенности; начальная конфигурация задаёт значимость как 0,55 × срочность + 0,45 × влияние, а уверенность — по заполненности профиля, качеству совпадения и проверке.
- `signals`: единая сущность для публикаций, изменений закона, закупок и сроков. Содержит источник, объяснение, действие, срок, значимость, уверенность, статус проверки и статус работы.

Миграция `0022_user_invitations` добавляет `user_invitations` и `password_reset_tokens`. Хранятся только хеши одноразовых токенов, время истечения и отметка использования. Сами токены показываются администратору только при создании ссылки.

Статусы сигнала: `new`, `in_progress`, `completed`, `not_relevant`. Для `not_relevant` обязательно сохраняется причина. Обновление статуса не меняет правила применимости.
