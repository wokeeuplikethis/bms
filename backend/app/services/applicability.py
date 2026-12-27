from __future__ import annotations

import re
from datetime import datetime, timezone


STATUS_LABELS = {
    "relevant": "Касается",
    "possible": "Возможно касается",
    "not_relevant": "Не касается",
    "insufficient_data": "Недостаточно данных",
}


def _normalize(value: str | None) -> str:
    return re.sub(r"\s+", " ", (value or "").casefold().replace("ё", "е")).strip()


def _as_values(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _prefix_match(codes: list[str], prefixes: list[str]) -> bool:
    return any(str(code).startswith(str(prefix)) for code in codes for prefix in prefixes)


def _condition_match(key: str, expected, profile: dict) -> tuple[bool | None, str | None]:
    allowed = _as_values(expected)
    if key == "legal_forms":
        value = profile.get("legal_form")
        field = "организационно-правовая форма"
        matched = value in allowed if value is not None else None
    elif key == "okved_prefixes":
        values = profile.get("okved_codes") or []
        field = "ОКВЭД"
        matched = _prefix_match(values, allowed) if values else None
    elif key == "okpd2_prefixes":
        values = profile.get("okpd2_codes") or []
        field = "ОКПД2"
        matched = _prefix_match(values, allowed) if values else None
    elif key == "tax_regimes":
        value = profile.get("tax_regime")
        field = "налоговый режим"
        matched = value in allowed if value else None
    elif key == "has_employees":
        value = profile.get("has_employees")
        field = "наличие работников"
        matched = value in allowed if value is not None else None
    elif key == "procurement_participation":
        value = profile.get("procurement_participation")
        field = "участие в закупках"
        matched = value in allowed if value and value != "unknown" else None
    elif key == "procurement_laws":
        participation = profile.get("procurement_participation")
        value = profile.get("procurement_law")
        if participation in {None, "", "unknown"}:
            matched = None
            field = "участие в закупках"
        elif participation not in {"planning", "participating"}:
            matched = False
            field = "участие в закупках"
        elif not value:
            matched = None
            field = "выбранный закон о закупках"
        else:
            field = "выбранный закон о закупках"
            matched = bool(set(allowed) & ({"44_fz", "223_fz"} if value == "both" else {value}))
    elif key == "region_codes":
        value = profile.get("region_code")
        field = "регион"
        matched = value in allowed if value else None
    elif key == "municipality_codes":
        value = profile.get("municipality_code")
        field = "муниципальное образование"
        matched = value in allowed if value else None
    elif key == "country_codes":
        value = profile.get("country_code")
        field = "страна"
        matched = value in allowed if value else None
    else:
        return False, None
    return matched, field if matched is None else None


def classify_document_topics(title: str | None, summary: str | None, rules: list) -> list[str]:
    """Assign descriptive topics from curated rule terms without asserting legal applicability."""
    text = _normalize(" ".join([title or "", summary or ""]))
    topics = []
    for rule in rules:
        if not getattr(rule, "is_active", True):
            continue
        excluded = [_normalize(term) for term in (getattr(rule, "exclude_terms", []) or [])]
        if any(term and term in text for term in excluded):
            continue
        terms = [_normalize(term) for term in (getattr(rule, "include_terms", []) or [])]
        if any(term and term in text for term in terms):
            topic = getattr(rule, "topic", None)
            if topic and topic not in topics:
                topics.append(topic)
    return topics


def evaluate_document_applicability(
    business,
    document,
    rules: list,
    *,
    okved_codes: list[str] | None = None,
    procurement_profile=None,
) -> dict:
    profile = {
        "legal_form": getattr(business, "legal_form", None),
        "country_code": getattr(business, "country_code", "RU"),
        "region_code": getattr(business, "region_territory_code", None),
        "municipality_code": getattr(business, "municipality_code", None),
        "tax_regime": getattr(business, "tax_regime", None),
        "has_employees": getattr(business, "has_employees", None),
        "okved_codes": okved_codes or [],
        "okpd2_codes": list(getattr(procurement_profile, "okpd2_codes", []) or []),
        "procurement_law": getattr(procurement_profile, "procurement_law", None),
        "procurement_participation": getattr(procurement_profile, "participation_status", None),
    }
    missing: set[str] = set()
    territory_level = getattr(document, "territory_level", "unknown") or "unknown"
    territory_code = getattr(document, "territory_code", None)
    if territory_level == "federal":
        pass
    elif territory_level == "region":
        if not profile["region_code"]:
            return {"status": "insufficient_data", "status_label": STATUS_LABELS["insufficient_data"], "score": 0, "matched_rules": [], "missing_fields": ["регион бизнеса"], "match_reasons": []}
        if not territory_code:
            return {"status": "insufficient_data", "status_label": STATUS_LABELS["insufficient_data"], "score": 0, "matched_rules": [], "missing_fields": ["территория документа"], "match_reasons": []}
        if profile["region_code"] != territory_code:
            return {"status": "not_relevant", "status_label": STATUS_LABELS["not_relevant"], "score": 0, "matched_rules": [], "missing_fields": [], "match_reasons": []}
    elif territory_level == "municipality":
        if not profile["municipality_code"]:
            return {"status": "insufficient_data", "status_label": STATUS_LABELS["insufficient_data"], "score": 0, "matched_rules": [], "missing_fields": ["муниципальное образование бизнеса"], "match_reasons": []}
        if not territory_code:
            return {"status": "insufficient_data", "status_label": STATUS_LABELS["insufficient_data"], "score": 0, "matched_rules": [], "missing_fields": ["территория документа"], "match_reasons": []}
        if profile["municipality_code"] != territory_code:
            return {"status": "not_relevant", "status_label": STATUS_LABELS["not_relevant"], "score": 0, "matched_rules": [], "missing_fields": [], "match_reasons": []}
    else:
        return {"status": "insufficient_data", "status_label": STATUS_LABELS["insufficient_data"], "score": 0, "matched_rules": [], "missing_fields": ["территория документа"], "match_reasons": []}

    document_law = getattr(document, "law_code", None) or getattr(document, "procurement_law", None)
    selected_law = profile["procurement_law"]
    if document_law in {"44_fz", "223_fz"}:
        participation = profile["procurement_participation"]
        if participation in {None, "", "unknown"}:
            return {
                "status": "insufficient_data",
                "status_label": STATUS_LABELS["insufficient_data"],
                "score": 0,
                "matched_rules": [],
                "missing_fields": ["участие в закупках"],
                "match_reasons": [],
            }
        if participation not in {"planning", "participating"}:
            return {
                "status": "not_relevant",
                "status_label": STATUS_LABELS["not_relevant"],
                "score": 0,
                "matched_rules": [],
                "missing_fields": [],
                "match_reasons": ["Бизнес не планирует участвовать и не участвует в закупках."],
            }
        if not selected_law:
            return {
                "status": "insufficient_data",
                "status_label": STATUS_LABELS["insufficient_data"],
                "score": 0,
                "matched_rules": [],
                "missing_fields": ["выбранный закон о закупках"],
                "match_reasons": [],
            }
        selected_laws = {"44_fz", "223_fz"} if selected_law == "both" else {selected_law}
        if document_law not in selected_laws:
            return {
                "status": "not_relevant",
                "status_label": STATUS_LABELS["not_relevant"],
                "score": 0,
                "matched_rules": [],
                "missing_fields": [],
                "match_reasons": ["Документ относится к закону, который не выбран в профиле закупок."],
            }

    document_forms = list(getattr(document, "legal_forms", []) or [])
    if document_forms and not profile["legal_form"]:
        return {
            "status": "insufficient_data",
            "status_label": STATUS_LABELS["insufficient_data"],
            "score": 0,
            "matched_rules": [],
            "missing_fields": ["организационно-правовая форма"],
            "match_reasons": [],
        }
    if document_forms and profile["legal_form"] not in document_forms:
        return {
            "status": "not_relevant",
            "status_label": STATUS_LABELS["not_relevant"],
            "score": 0,
            "matched_rules": [],
            "missing_fields": [],
            "match_reasons": ["Документ ограничен другой организационно-правовой формой."],
        }

    text = _normalize(" ".join([getattr(document, "title", "") or "", getattr(document, "summary", "") or ""]))
    topics = {_normalize(topic) for topic in (getattr(document, "topics", []) or [])}
    matched_rules = []
    total_score = 0

    for rule in rules:
        if not getattr(rule, "is_active", True):
            continue

        # First establish that the document is about this rule. Missing profile
        # fields must not make unrelated documents look applicable.
        excluded = [_normalize(term) for term in (getattr(rule, "exclude_terms", []) or [])]
        if any(term and term in text for term in excluded):
            continue
        include = [_normalize(term) for term in (getattr(rule, "include_terms", []) or [])]
        matched_terms = [term for term in include if term and term in text]
        topic = getattr(rule, "topic", None)
        topic_match = bool(topic and _normalize(topic) in topics)
        if include and not matched_terms and not topic_match:
            continue
        if not include and not topic_match:
            continue

        conditions = getattr(rule, "conditions", {}) or {}
        rule_matches = True
        rule_missing = []
        matched_conditions = []
        condition_labels = {
            "legal_forms": "организационно-правовая форма",
            "okved_prefixes": "ОКВЭД",
            "okpd2_prefixes": "ОКПД2",
            "tax_regimes": "налоговый режим",
            "has_employees": "наличие работников",
            "procurement_participation": "участие в закупках",
            "procurement_laws": "выбранный закон о закупках",
            "region_codes": "регион",
            "municipality_codes": "муниципальное образование",
            "country_codes": "страна",
        }
        profile_keys = {
            "legal_forms": "legal_form",
            "okved_prefixes": "okved_codes",
            "okpd2_prefixes": "okpd2_codes",
            "tax_regimes": "tax_regime",
            "has_employees": "has_employees",
            "procurement_participation": "procurement_participation",
            "procurement_laws": "procurement_law",
            "region_codes": "region_code",
            "municipality_codes": "municipality_code",
            "country_codes": "country_code",
        }
        for key, expected in conditions.items():
            matched, missing_field = _condition_match(key, expected, profile)
            if missing_field:
                rule_missing.append(missing_field)
            elif matched is True:
                actual = profile.get(profile_keys.get(key, key))
                if key in {"okved_prefixes", "okpd2_prefixes"}:
                    prefixes = [str(value) for value in _as_values(expected)]
                    actual = [
                        str(code) for code in (actual or [])
                        if any(str(code).startswith(prefix) for prefix in prefixes)
                    ]
                elif key == "procurement_laws":
                    actual = ["44_fz", "223_fz"] if actual == "both" else [actual]
                    actual = [value for value in actual if value in _as_values(expected)]
                elif not isinstance(actual, list):
                    actual = [actual]
                matched_conditions.append({
                    "field": condition_labels.get(key, key),
                    "values": actual if isinstance(actual, list) else [actual],
                })
            if matched is False:
                rule_matches = False
                break
        if not rule_matches:
            continue
        if rule_missing:
            missing.update(rule_missing)
            continue

        matched_rules.append({
            "slug": getattr(rule, "slug", ""),
            "version": int(getattr(rule, "version", 1)),
            "topic": topic,
            "weight": int(getattr(rule, "weight", 50)),
            "explanation": getattr(rule, "explanation", ""),
            "matched_terms": matched_terms,
            "matched_conditions": matched_conditions,
        })
        total_score += int(getattr(rule, "weight", 50))

    status = "insufficient_data" if not matched_rules and missing else (
        "not_relevant" if not matched_rules else ("possible" if missing or total_score < 60 else "relevant")
    )
    return {
        "status": status,
        "status_label": STATUS_LABELS[status],
        "score": min(total_score, 100),
        "matched_rules": matched_rules,
        "missing_fields": sorted(missing),
        "match_reasons": [item["explanation"] for item in matched_rules if item["explanation"]],
        "matched_traits": [
            condition
            for item in matched_rules
            for condition in item.get("matched_conditions", [])
        ],
        "relevance_level": "high" if total_score >= 80 else "medium",
    }


def persist_applicability_result(db, business_id, document_id, result: dict, rule_version: int = 1) -> None:
    from app.models.applicability import ApplicabilityResult

    row = db.query(ApplicabilityResult).filter(
        ApplicabilityResult.business_id == business_id,
        ApplicabilityResult.document_id == document_id,
    ).first()
    if row is None:
        row = ApplicabilityResult(business_id=business_id, document_id=document_id)
        db.add(row)
    row.status = result["status"]
    row.score = result["score"]
    row.matched_rules = result["matched_rules"]
    row.missing_fields = result["missing_fields"]
    row.rule_version = rule_version
    row.evaluated_at = datetime.now(timezone.utc)



def recalculate_applicability(db, *, business_ids=None, document_ids=None) -> dict:
    """Re-evaluate persisted results after a profile, rule or document classification changes."""
    from app.models.business import Business, BusinessOkved
    from app.models.legislation import LegalDocument
    from app.models.procurement import ProcurementProfile
    from app.models.applicability import ApplicabilityRule

    businesses_query = db.query(Business)
    if business_ids is not None:
        businesses_query = businesses_query.filter(Business.id.in_(list(business_ids)))
    businesses = businesses_query.all()

    documents_query = db.query(LegalDocument).filter(
        LegalDocument.document_type != "normative_base_text"
    )
    if document_ids is not None:
        documents_query = documents_query.filter(LegalDocument.id.in_(list(document_ids)))
    documents = documents_query.all()
    rules = db.query(ApplicabilityRule).filter(ApplicabilityRule.is_active.is_(True)).all()
    rule_version = max((int(rule.version or 1) for rule in rules), default=1)

    evaluated = 0
    for business in businesses:
        okved_codes = [
            row[0] for row in db.query(BusinessOkved.okved_code)
            .filter(BusinessOkved.business_id == business.id).all()
        ]
        procurement_profile = db.query(ProcurementProfile).filter(
            ProcurementProfile.business_id == business.id
        ).first()
        for document in documents:
            result = evaluate_document_applicability(
                business,
                document,
                rules,
                okved_codes=okved_codes,
                procurement_profile=procurement_profile,
            )
            persist_applicability_result(db, business.id, document.id, result, rule_version)
            evaluated += 1
    return {
        "businesses_evaluated": len(businesses),
        "documents_evaluated": len(documents),
        "results_updated": evaluated,
        "rule_version": rule_version,
    }
