from __future__ import annotations

import json
import re
from html import unescape
from typing import Any


class DraftingError(RuntimeError):
    """Raised when a safe cover-letter draft cannot be produced."""


_TAG_RE = re.compile(r"<[^>]+>")
_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")
_FORBIDDEN_CLAIMS = (
    (
        r"стейкхолдер\w*",
        "В тексте использовано нежелательное слово «стейкхолдеры».",
    ),
    (
        r"идеально\s+подхож\w*",
        "Убрана чрезмерная оценка соответствия вакансии.",
    ),
    (
        r"(?:управлял|руководил|распоряжал\w*)\s+(?:самостоятельно\s+)?бюджет\w*",
        "Есть неподтверждённое утверждение об управлении бюджетом.",
    ),
    (
        r"(?:управлял|руководил|эксплуатировал)\s+(?:спортивн\w*\s+)?(?:объект\w*|арен\w*|стадион\w*)",
        "Есть неподтверждённое утверждение об управлении или эксплуатации спортивного объекта.",
    ),
    (
        r"работ\w*\s+за\s+рубежом|международн\w*\s+опыт\w*\s+работ\w*\s+за\s+границ\w*",
        "Международные мероприятия проходили в Москве; работа за рубежом не подтверждена.",
    ),
    (
        r"сократил\w*.{0,40}25\s*%",
        "Запрещённая количественная метрика сокращения цикла сделки.",
    ),
    (
        r"(?:самостоятельно\s+)?заключал\w*\s+договор\w*",
        "Есть неподтверждённое утверждение о самостоятельном заключении договоров.",
    ),
    (
        r"управлял\w*\s+процесс\w*|оптимизировал\w*\s+цепочк\w*\s+проект\w*",
        "Есть неподтверждённое обобщение об управлении процессами или оптимизации проектных цепочек.",
    ),
    (
        r"(?:обеспечивал|отвечал\s+за)\s+заключен\w*\s+договор\w*",
        "Формулировка преувеличивает роль кандидата в принятии решения о заключении договоров.",
    ),
    (
        r"(?:управлял|распоряжал\w*)\s+ресурс\w*",
        "Формулировка может преувеличивать полномочия по управлению ресурсами.",
    ),
)


SYSTEM_PROMPT = """Ты готовишь черновик сопроводительного письма на русском языке.
Работай только с переданными проверенными фактами кандидата. Это единственный
источник сведений о его опыте, полномочиях, достижениях и числах.

Правила:
- Не выдумывай обязанности, полномочия, результаты, метрики, бюджеты и масштабы.
- Не превращай координацию в управление объектом, бюджетом, технической реализацией
  или подписание документов.
- Не используй обобщения «управлял процессами» и «оптимизировал цепочки проектов», если это прямо не подтверждено фактами.
- Не приписывай кандидату работу за рубежом: международные мероприятия проходили в Москве.
- Не называй кандидата руководителем команды, если выбранные факты этого не подтверждают.
- Не копируй требования вакансии так, будто это уже достижения кандидата.
- Не перечисляй пробелы кандидата и не используй самообесценивающие оговорки.
- Не пиши «идеально подхожу», «стейкхолдеры» и шаблонные общие фразы.
- Выбери 2–4 наиболее сильных факта, прямо полезных работодателю.
- Пиши конкретно, уверенно и естественно, без рекламного пафоса.
- Объём письма: ориентировочно 700–1 200 знаков. Не добавляй выдуманные имя,
  контакты, даты, зарплатные ожидания или обещания.
- Верни только JSON с ключами: letter (строка), used_fact_ids (массив ID
  использованных фактов), warnings (массив замечаний; обычно пустой).
"""


def _clean_description(value: Any) -> str:
    raw = unescape(_TAG_RE.sub(" ", str(value or "")))
    return re.sub(r"\s+", " ", raw).strip()


def build_letter_messages(
    vacancy: dict[str, Any],
    selection: dict[str, Any],
) -> list[dict[str, str]]:
    selected_facts = [
        {
            "id": fact.get("id", ""),
            "confidence": fact.get("confidence", ""),
            "text": fact.get("text") or fact.get("safe_wording") or "",
        }
        for fact in selection.get("selected_facts", [])
        if fact.get("id") and (fact.get("text") or fact.get("safe_wording"))
    ]
    if not selected_facts:
        raise DraftingError(
            "Для этой вакансии не отобраны подходящие факты. Черновик не создавался."
        )

    payload = {
        "vacancy": {
            "title": str(vacancy.get("title") or ""),
            "company": str(vacancy.get("company") or ""),
            "description": _clean_description(
                vacancy.get("raw_text") or vacancy.get("description") or ""
            )[:12000],
        },
        "chosen_resume": f"Резюме №{selection.get('primary_resume_number', '')}",
        "selected_verified_facts": selected_facts,
    }
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                "Подготовь адресное сопроводительное письмо по этим данным. "
                "Не добавляй сведения, которых нет в проверенных фактах.\n\n"
                + json.dumps(payload, ensure_ascii=False, indent=2)
            ),
        },
    ]


def _parse_model_json(content: str) -> dict[str, Any]:
    raw = content.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^\`\`\`(?:json)?\s*", "", raw, flags=re.IGNORECASE)
        raw = re.sub(r"\s*\`\`\`$", "", raw)
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        start, end = raw.find("{"), raw.rfind("}")
        if start < 0 or end <= start:
            raise DraftingError("Модель вернула ответ не в формате JSON.")
        try:
            parsed = json.loads(raw[start : end + 1])
        except json.JSONDecodeError as exc:
            raise DraftingError("Не удалось разобрать JSON-ответ модели.") from exc
    if not isinstance(parsed, dict):
        raise DraftingError("Ответ модели должен быть JSON-объектом.")
    return parsed


def validate_letter_draft(
    letter: str,
    used_fact_ids: list[str],
    selected_facts: list[dict[str, Any]],
    model_warnings: list[str] | None = None,
) -> list[str]:
    warnings = [str(item) for item in (model_warnings or []) if str(item).strip()]
    clean_letter = str(letter or "").strip()
    allowed_ids = {
        str(fact.get("id"))
        for fact in selected_facts
        if fact.get("id")
    }
    unknown_ids = sorted(set(map(str, used_fact_ids)) - allowed_ids)
    if unknown_ids:
        warnings.append(
            "Модель сослалась на факты, которых нет в отобранном наборе: "
            + ", ".join(unknown_ids)
            + "."
        )
    if not used_fact_ids:
        warnings.append("Модель не указала, какие проверенные факты использовала.")
    if len(clean_letter) < 250:
        warnings.append("Черновик слишком короткий: проверь, раскрывает ли он ценность опыта.")
    if len(clean_letter) > 1800:
        warnings.append("Черновик длиннее 1 800 знаков; его нужно сократить.")

    for pattern, message in _FORBIDDEN_CLAIMS:
        if re.search(pattern, clean_letter, flags=re.IGNORECASE | re.DOTALL):
            warnings.append(message)

    fact_numbers = {
        number
        for fact in selected_facts
        for number in _NUMBER_RE.findall(str(fact.get("text") or fact.get("safe_wording") or ""))
    }
    letter_numbers = set(_NUMBER_RE.findall(clean_letter))
    unsupported_numbers = sorted(letter_numbers - fact_numbers)
    if unsupported_numbers:
        warnings.append(
            "В черновике есть числа, которых нет в выбранных фактах: "
            + ", ".join(unsupported_numbers)
            + ". Проверь, не перенесла ли модель требования вакансии в опыт кандидата."
        )

    careful_ids = {
        str(fact.get("id"))
        for fact in selected_facts
        if fact.get("confidence") == "careful"
    }
    if careful_ids.intersection(map(str, used_fact_ids)):
        warnings.append(
            "Использован факт, требующий особенно аккуратной формулировки; проверь его перед отправкой."
        )
    return list(dict.fromkeys(warnings))


def _parse_valid_draft_response(response: dict[str, Any]) -> dict[str, Any]:
    parsed = _parse_model_json(str(response.get("content") or ""))
    if not isinstance(parsed.get("letter"), str):
        raise DraftingError("JSON-ответ не содержит строковое поле letter.")
    if not isinstance(parsed.get("used_fact_ids"), list):
        raise DraftingError("JSON-ответ не содержит массив used_fact_ids.")
    return parsed


def generate_cover_letter(
    client: Any,
    vacancy: dict[str, Any],
    selection: dict[str, Any],
) -> dict[str, Any]:
    selected_facts = list(selection.get("selected_facts") or [])
    messages = build_letter_messages(vacancy, selection)
    response = client.chat_json(messages)
    first_content = str(response.get("content") or "")
    try:
        parsed = _parse_valid_draft_response(response)
    except DraftingError as first_error:
        repair_messages = [
            *messages,
            {"role": "assistant", "content": first_content[:6000]},
            {
                "role": "user",
                "content": (
                    "Предыдущий ответ не прошёл проверку JSON. Исправь только формат "
                    "и структуру. Не добавляй и не меняй факты кандидата. Верни один "
                    "корректный JSON-объект с полями letter (строка), used_fact_ids "
                    "(массив строк) и warnings (массив строк). Без Markdown и пояснений."
                ),
            },
        ]
        repair_response = client.chat_json(repair_messages)
        try:
            parsed = _parse_valid_draft_response(repair_response)
        except DraftingError as second_error:
            second_content = str(repair_response.get("content") or "")
            raise DraftingError(
                "Модель дважды вернула некорректный JSON "
                f"(первый ответ: {len(first_content)} символов; "
                f"повторный: {len(second_content)} символов). "
                f"Первая ошибка: {first_error} Вторая ошибка: {second_error}"
            ) from second_error

    letter = str(parsed.get("letter") or "").strip()
    raw_ids = parsed.get("used_fact_ids") or []
    if not isinstance(raw_ids, list):
        raw_ids = []
    used_fact_ids = [str(item) for item in raw_ids if str(item).strip()]
    raw_warnings = parsed.get("warnings") or []
    if not isinstance(raw_warnings, list):
        raw_warnings = [str(raw_warnings)]

    warnings = validate_letter_draft(
        letter,
        used_fact_ids,
        selected_facts,
        model_warnings=raw_warnings,
    )
    return {
        "letter": letter,
        "used_fact_ids": used_fact_ids,
        "warnings": warnings,
        "status": "Требует проверки" if warnings else "Черновик готов — требуется проверка",
        "model": str(response.get("model") or ""),
        "human_review_required": True,
    }
