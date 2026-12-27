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
