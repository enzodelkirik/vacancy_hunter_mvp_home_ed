from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from application_assistant.selector import select_candidate_profile


PROFILE_TITLES = {
    "P1": "Резюме №1 — спортивные проекты и мероприятия",
    "P2": "Резюме №4 — спортивные объекты и партнёрства",
    "P3": "Резюме №3 — безопасность и проверка контрагентов",
    "P4": "Резюме №5 — корпоративные клиенты и B2B",
    "P5": "Резюме №2 — операционное управление и проекты",
}


def load_candidate_facts(path: str | Path | None = None) -> dict[str, Any]:
    registry_path = Path(path) if path else (
        Path(__file__).resolve().parents[1] / "data" / "candidate_facts.json"
    )
    with registry_path.open("r", encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, dict) or not isinstance(data.get("facts"), list):
        raise ValueError("Реестр фактов кандидата имеет неверную структуру.")
    return data


def build_application_plans(
    vacancies: list[dict[str, Any]],
    facts_registry: dict[str, Any],
    min_score: float = 62.0,
    max_facts: int = 8,
) -> list[dict[str, Any]]:
    plans: list[dict[str, Any]] = []
    for vacancy in vacancies:
        status = str(vacancy.get("status") or "new").strip().lower()
        if status in {"applied", "rejected", "skip", "hold"}:
            continue

        try:
            score = float(vacancy.get("total_score") or vacancy.get("score") or 0)
        except (TypeError, ValueError):
            score = 0.0
        if score < min_score:
            continue

        raw_text = str(vacancy.get("raw_text") or "")
        selection = select_candidate_profile(
            {
                "vacancy_id": vacancy.get("vacancy_id"),
                "title": vacancy.get("title"),
                "description": raw_text,
            },
            facts_registry,
            max_facts=max_facts,
        )

        primary = selection["primary_profile"]
        secondary = selection["secondary_profiles"]
        selected_facts = selection["selected_facts"]
        fact_lines = [
            f'{fact["id"]}: {fact["text"]}'
            for fact in selected_facts
            if fact.get("text")
        ]
        gap_lines = [gap["message"] for gap in selection["gaps"]]

        if selection["domain"] == "sports_event":
            reason = (
                "Спортивный контекст и организация мероприятий определяют основное "
                "резюме №1; корпоративные и операционные компетенции используются "
                "как дополнительные аргументы."
            )
        elif primary == "P1":
            reason = (
                "Спортивная предметная область является главным основанием выбора "
                "резюме №1; окончательный выбор требует проверки описания вакансии."
            )
        else:
            reason = (
                f'Основной профиль выбран по содержанию вакансии ({primary}); '
                "проверьте, что он соответствует главной функции должности."
            )

        secondary_titles = [
            PROFILE_TITLES.get(code, code) for code in secondary
        ]
        plans.append(
            {
                "vacancy_id": str(vacancy.get("vacancy_id") or ""),
                "title": str(vacancy.get("title") or ""),
                "company": str(vacancy.get("company") or ""),
                "url": str(vacancy.get("url") or ""),
                "score": round(score, 2),
                "primary_resume": PROFILE_TITLES.get(primary, primary),
                "secondary_resumes": "; ".join(secondary_titles),
                "reason": reason,
                "facts": "\n".join(fact_lines) or "Подходящие факты автоматически не отобраны — требуется ручная проверка.",
                "gaps": "\n".join(gap_lines) or "Специальные пробелы по текущим правилам не выявлены.",
                "description_status": "Описание загружено" if raw_text.strip() else "Описание не загружено — проверить вручную",
                "review_status": "Требует проверки",
            }
        )

    plans.sort(key=lambda item: item["score"], reverse=True)
    return plans
