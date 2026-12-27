from __future__ import annotations

import re


def match_business_document(
    title: str,
    summary: str | None,
    okved_codes: list[str],
    tax_regime: str | None,
    municipality: str | None,
) -> dict | None:
    text = f"{title} {summary or ''}".casefold().replace("ё", "е")
    codes = [code.strip() for code in okved_codes]
    dairy_business = any(code.startswith(("10.51", "10.52")) for code in codes)

    title_text = title.casefold().replace("ё", "е")
    if dairy_business:
        if "веста" in title_text:
            return None
        if "описи животных" in text or "дойных животных" in text:
            return {
                "category": "Ветеринарные документы поставщиков",
                "relevance_level": "medium",
                "relevance_reason": "Изменение касается ветеринарных документов на дойных животных и может затронуть поставщиков молочного сырья.",
            }
        if any(term in text for term in ("меркур", "жирового баланса", "молокопереработ")):
            return {
                "category": "Ветеринарный контроль и «Меркурий»",
                "relevance_level": "high",
                "relevance_reason": "Совпадает с ОКВЭД производства молочной продукции: публикация касается ветеринарной прослеживаемости или производственных транзакций.",
            }
        if any(term in text for term in ("маркировк", "честный знак", "молочной продукции", "молочная продукция")):
            return {
                "category": "Маркировка молочной продукции",
                "relevance_level": "high",
                "relevance_reason": "Публикация касается маркировки и оборота молочной продукции, относящейся к профилю бизнеса.",
            }
        if any(term in text for term in ("тр тс 033", "безопасности молока", "молочн", "сыр")):
            return {
                "category": "Безопасность молочной продукции",
                "relevance_level": "high",
                "relevance_reason": "Публикация затрагивает требования к производству, безопасности или обращению молочной продукции.",
            }

    if any(term in text for term in ("44-фз", "223-фз", "госзакуп", "закупк", "контрактной системе", "единой информационной системе в сфере закупок")):
        return {
            "category": "Государственные закупки",
            "relevance_level": "medium",
            "relevance_reason": "Изменение касается правил государственных или корпоративных закупок и может затрагивать компанию как поставщика.",
        }

    if (tax_regime or "").upper() == "USN" and any(term in text for term in ("усн", "упрощеннои систем", "упрощенной систем", "упрощенная система налогообложения")):
        return {
            "category": "Налоги и УСН",
            "relevance_level": "high",
            "relevance_reason": "Профиль бизнеса использует УСН; публикация прямо касается упрощенной системы налогообложения.",
        }

    # Match only the municipality actually configured for this business.
    # A non-empty municipality must never make every Saint Petersburg publication relevant.
    place = (municipality or "").casefold().replace("ё", "е").strip()
    place = re.sub(r"^(?:г\.?|город)\s+", "", place)
    normalized_text = " " + " ".join(re.findall(r"\w+", text, flags=re.UNICODE)) + " "
    normalized_place = " ".join(re.findall(r"\w+", place, flags=re.UNICODE))
    if len(normalized_place) >= 4 and f" {normalized_place} " in normalized_text:
        return {
            "category": "Региональные требования",
            "relevance_level": "medium",
            "relevance_reason": f"Публикация содержит региональную привязку, совпадающую с профилем бизнеса ({municipality}).",
        }

    return None
