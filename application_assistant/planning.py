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

TOPIC_TITLES = {
    "sports_events": "спорт и мероприятия",
    "sports_venues": "спортивные объекты",
    "major_event": "крупные международные события",
    "venue_preparation": "подготовка инфраструктуры",
    "contractors": "подрядчики",
    "team_management": "управление командой",
    "corporate_clients": "корпоративные клиенты",
    "partnerships": "партнёрства и спонсорство",
    "negotiations": "переговоры",
    "proposals": "коммерческие предложения",
    "warm_sales": "тёплые каналы привлечения",
    "contracts": "договоры",
    "client_service": "сопровождение клиентов",
    "operations": "операционная деятельность",
    "executive_support": "поддержка руководства",
    "tenders": "тендеры",
    "due_diligence": "проверка контрагентов и рисков",
    "counterparty_checks": "проверка контрагентов и клиентов",
    "documentation": "документооборот",
    "hr_administration": "кадровое администрирование",
    "hr_regulations": "кадровые регламенты",
    "process_design": "выстраивание процессов",
    "sports_organizations": "спортивные организации",
    "public_authorities": "государственные структуры",
    "stakeholder_coordination": "межфункциональное взаимодействие",
    "subsidiaries": "дочерние общества",
    "coordination": "координация",
    "problem_solving": "решение оперативных вопросов",
    "security_coordination": "взаимодействие по вопросам безопасности",
    "approvals": "согласования",
    "inspections": "проверки и инвентаризация",
    "reorganization": "реорганизация",
    "project_coordination": "проектная координация",
    "reporting": "отчётность",
    "independent_function": "самостоятельное ведение направления",
    "commercial_projects": "коммерческие проекты",
    "client_scale": "масштаб корпоративных клиентов",
    "media_operations": "медиа и пресс-центр",
    "sponsors": "спонсорские и фан-зоны",
    "event_scale": "масштаб мероприятий",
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
        fact_lines = []
        for fact in selected_facts:
            if not fact.get("text"):
                continue
            matched_topics = [
                TOPIC_TITLES.get(topic, topic)
                for topic in fact.get("matched_topics", [])
            ]
            topic_note = f' [{", ".join(matched_topics)}]' if matched_topics else ""
            fact_lines.append(f'{fact["id"]}{topic_note}: {fact["text"]}')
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
