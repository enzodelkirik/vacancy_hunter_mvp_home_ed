from __future__ import annotations

import re
from typing import Any


_HTML_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")

# Профиль P1 получает приоритет только при наличии спортивного контекста.
# Слова «event» и «мероприятия» сами по себе спортивный профиль не включают.
_SPORT_RE = re.compile(
    r"\b(спорт\w*|sport\w*|футбол\w*|хокке\w*|теннис\w*|баскетбол\w*|"
    r"волейбол\w*|федерац\w*|турнир\w*|соревнован\w*|чемпионат\w*|"
    r"спартакиад\w*|олимпиад\w*|матч\w*)\b",
    re.IGNORECASE,
)
_SECURITY_RE = re.compile(
    r"безопасност\w*|security|охран\w*|режим\w*|контрагент\w*|"
    r"due\s+diligence|комплаенс|compliance|провер\w*|риск\w*",
    re.IGNORECASE,
)
_FACILITY_RE = re.compile(
    r"спортивн\w*\s+(?:объект\w*|комплекс\w*|площадк\w*)|"
    r"стадион\w*|арен\w*|инфраструктур\w*|venue|facility",
    re.IGNORECASE,
)
_P5_TITLE_RE = re.compile(
    r"операционн\w*|\bcoo\b|руководител\w*\s+проект|"
    r"project\s+manager|организационн\w*\s+развит|"
    r"помощник\s+руководител|assistant",
    re.IGNORECASE,
)
_EVENT_RE = re.compile(
    r"\b(мероприят\w*|event\w*|ивент\w*|событи\w*|турнир\w*|"
    r"соревнован\w*|чемпионат\w*)\b",
    re.IGNORECASE,
)

_PROFILE_PATTERNS: dict[str, tuple[tuple[str, int], ...]] = {
    "P1": (
        (r"спорт\w*|sport\w*|футбол\w*|хокке\w*|теннис\w*|баскетбол\w*|волейбол\w*|федерац\w*|турнир\w*|соревнован\w*|чемпионат\w*", 5),
        (r"мероприят\w*|event\w*|ивент\w*|событи\w*", 3),
    ),
    "P2": (
        (r"спортивн\w*\s+(?:объект\w*|комплекс\w*|площадк\w*)|стадион\w*|арен\w*|инфраструктур\w*", 4),
        (r"спонсор\w*|партнер\w*|партнёр\w*", 2),
    ),
    "P3": (
        (r"безопасност\w*|security|охран\w*|режим\w*|контрагент\w*|due\s+diligence|комплаенс|compliance|проверк\w*|риск\w*", 4),
    ),
    "P4": (
        (r"корпоративн\w*\s+клиент\w*|b2b|key\s+account|account\s+(?:manager|director)|аккаунт|партнер\w*|партнёр\w*|спонсор\w*|продаж\w*", 3),
        (r"переговор\w*|коммерческ\w*\s+предложен\w*|продвижен\w*", 2),
    ),
    "P5": (
        (r"операцион\w*|coo|координац\w*|управлен\w*\s+проект\w*|проект\w*", 3),
        (r"подрядчик\w*|логистик\w*|бюджет\w*|смет\w*|площадк\w*|организац\w*|gis|\bit\b", 2),
    ),
}

_PROFILE_TO_RESUME = {"P1": 1, "P2": 4, "P3": 3, "P4": 5, "P5": 2}


def _clean(value: Any) -> str:
    text = str(value or "")
    text = _HTML_RE.sub(" ", text)
    return _SPACE_RE.sub(" ", text).strip().lower()


def _has(pattern: str, text: str) -> bool:
    return re.search(pattern, text, flags=re.IGNORECASE) is not None


def _profile_scores(text: str) -> dict[str, int]:
    scores: dict[str, int] = {}
    for profile, patterns in _PROFILE_PATTERNS.items():
        scores[profile] = sum(
            weight for pattern, weight in patterns if _has(pattern, text)
        )
    return scores


def _fact_relevance(fact: dict[str, Any], text: str, selected_profiles: set[str]) -> int:
    profiles = set(fact.get("profiles") or [])
    if not profiles.intersection(selected_profiles):
        return 0

    fact_text = _clean(
        " ".join(
            str(fact.get(key) or "")
            for key in ("category", "fact", "safe_wording")
        )
    )
    score = 1
    for token in (
        "спортив", "мероприят", "турнир", "чемпионат", "подрядчик",
        "координац", "корпоратив", "переговор", "партнер", "партнёр",
        "инфраструктур", "бюджет", "смет", "логистик",
    ):
        if token in text and token in fact_text:
            score += 2
    return score


def _identify_gaps(text: str, facts: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Internal warnings only; never present these as self-deprecating letter text."""
    gaps: list[dict[str, str]] = []
    fact_text = _clean(" ".join(
        str(f.get("category") or "") + " " + str(f.get("fact") or "")
        for f in facts
    ))

    checks = (
        (
            r"бюджет\w*|смет\w*|финансов\w*\s+план",
            "budget_management",
            "В вакансии есть бюджетная ответственность; подтверждённого факта управления бюджетом в реестре нет.",
            r"управлен\w*\s+бюджет\w*|распоряжен\w*\s+бюджет\w*|формирован\w*\s+бюджет\w*",
        ),
        (
            r"волонт[её]р\w*",
            "volunteer_programs",
            "В вакансии упоминаются волонтёрские программы; соответствующий опыт в реестре не описан.",
            r"волонт[её]р\w*",
        ),
        (
            r"smm|социальн\w*\s+сет\w*|контент\w*",
            "smm_content",
            "В вакансии есть SMM или контентные задачи; соответствующий опыт в реестре не описан.",
            r"smm|социальн\w*\s+сет\w*|контент\w*",
        ),
        (
            r"500\s*\+|более\s+500|свыше\s+500",
            "large_scale_requirement",
            "В вакансии указан масштаб 500+; реестр не подтверждает сопоставимый масштаб именно по этому показателю.",
            r"500\s*\+|более\s+500|свыше\s+500",
        ),
    )
    for vacancy_pattern, code, message, evidence_pattern in checks:
        if _has(vacancy_pattern, text) and not _has(evidence_pattern, fact_text):
            gaps.append({"code": code, "message": message})
    return gaps


def select_candidate_profile(
    vacancy: dict[str, Any],
    facts_registry: dict[str, Any],
    max_facts: int = 12,
) -> dict[str, Any]:
    """Choose a primary resume profile and relevant verified candidate facts.

    The selector is deterministic and intentionally conservative. It does not
    generate application text or submit applications.
    """
    title = _clean(vacancy.get("title"))
    description = _clean(
        vacancy.get("description")
        or vacancy.get("raw_text")
        or vacancy.get("body")
        or ""
    )
    text = f"{title} {description}".strip()

    has_sport = _has(_SPORT_RE.pattern, text)
    has_event = _has(_EVENT_RE.pattern, text)
    scores = _profile_scores(text)

    title_lower = title
    sports_partnership_role = (
        has_sport
        and _has(r"партнер\w*|партнёр\w*|спонсор\w*|sponsorship|account\s+manager|аккаунт", text)
        and _has(r"account\s+manager|аккаунт|агент|agent|менеджер\w*\s+спортивн", title_lower)
    )
    sports_branding_role = (
        has_sport
        and _has(r"руководител\w*.*(?:бренд|спонсор)|head.*(?:brand|sponsor)", title_lower)
    )
    sports_account_director = (
        has_sport
        and _has(r"account\s+director|директор\w*.*(?:клиент|аккаунт)", title_lower)
    )
    event_operations_role = (
        has_event
        and _has(r"операционн\w*.*директор|event.*director|руководител\w*.*мероприят", title_lower)
        and _has(r"подрядчик\w*|смет\w*|договор\w*", text)
    )

    # Сначала определяем ведущую функцию должности, а не просто самое частое слово.
    if _has(r"безопасност\w*|security|охран\w*|режим\w*", title_lower):
        primary = "P3"
    elif has_sport and _has(_FACILITY_RE.pattern, text):
        primary = "P2"
    elif sports_partnership_role:
        primary = "P2"
    elif sports_branding_role:
        primary = "P1"
    elif has_sport and (has_event or sports_account_director or _has(r"статист\w*|statistic", title_lower)):
        primary = "P1"
    elif event_operations_role:
        primary = "P1"
    elif _has(r"account\s+(?:manager|director)|аккаунт|менеджер\w*\s+по\s+продаж|партн[её]рств|агент.*спонсор", title_lower):
        primary = "P4"
    elif _has(_P5_TITLE_RE.pattern, title_lower):
        primary = "P5"
    elif _has(_SECURITY_RE.pattern, text):
        primary = "P3"
    elif has_sport and has_event:
        primary = "P1"
    else:
        primary = max(scores, key=lambda key: (scores[key], -int(key[1:])))
        if scores[primary] == 0:
            primary = "P5"

    p1_domain_match = (
        has_sport
        and (
            has_event
            or sports_account_director
            or sports_branding_role
            or _has(r"статист\\w*|statistic", title_lower)
        )
    ) or event_operations_role
    if not p1_domain_match:
        scores["P1"] = 0
    if sports_partnership_role:
        scores["P2"] += 5
    if has_sport and not sports_partnership_role and _has(r"партнер\w*|партнёр\w*|спонсор\w*|sponsorship", text):
        scores["P2"] += 5

    ranked = sorted(
        (profile for profile in scores if profile != primary),
        key=lambda profile: (-scores[profile], int(profile[1:])),
    )
    secondary = [profile for profile in ranked if scores[profile] > 0][:2]

    facts = list(facts_registry.get("facts") or [])
    selected_profiles = {primary, *secondary}
    ranked_facts = sorted(
        (
            (_fact_relevance(fact, text, selected_profiles), index, fact)
            for index, fact in enumerate(facts)
        ),
        key=lambda item: (-item[0], item[1]),
    )
    selected_facts = [
        {
            "id": fact.get("id", ""),
            "category": fact.get("category", ""),
            "text": fact.get("safe_wording") or fact.get("fact") or "",
            "confidence": fact.get("confidence", ""),
            "profiles": fact.get("profiles") or [],
        }
        for relevance, _, fact in ranked_facts
        if relevance > 0
    ][:max_facts]

    return {
        "vacancy_id": str(vacancy.get("vacancy_id") or vacancy.get("id") or ""),
        "vacancy_title": str(vacancy.get("title") or ""),
        "primary_profile": primary,
        "primary_resume_number": _PROFILE_TO_RESUME[primary],
        "secondary_profiles": secondary,
        "profile_scores": scores,
        "domain": "sports_event" if has_sport and has_event else "general",
        "selected_facts": selected_facts,
        "gaps": _identify_gaps(text, facts),
        "human_review_required": True,
    }
