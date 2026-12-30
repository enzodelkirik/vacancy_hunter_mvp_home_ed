from __future__ import annotations

import re
from typing import Any


_HTML_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")

# Список корпоративных льгот, а не описание деятельности работодателя.
# Убираем только перечисление после формулировки «спортивные клубы:».
_SPORT_BENEFIT_LIST_RE = re.compile(
    r"\bспортивн\w*\s+клуб\w*\s*[:：—–-]\s*"
    r"(?:футбол\w*|хокке\w*|теннис\w*|баскетбол\w*|волейбол\w*|"
    r"бег\w*|шахмат\w*|киберспорт\w*|плаван\w*|фитнес\w*)"
    r"(?:\s*[,;/|]\s*(?:футбол\w*|хокке\w*|теннис\w*|баскетбол\w*|"
    r"волейбол\w*|бег\w*|шахмат\w*|киберспорт\w*|плаван\w*|фитнес\w*))*",
    re.IGNORECASE,
)

# Одиночное слово «федерация» не является спортивным якорем.
_SPORT_FEDERATION_RE = re.compile(
    r"\b(?:спортивн\w*\s+федерац\w*|"
    r"федерац\w*\s+(?:по\s+)?(?:футбол\w*|хокке\w*|теннис\w*|"
    r"баскетбол\w*|волейбол\w*|легк\w*\s+атлетик\w*|плаван\w*|"
    r"гимнастик\w*|единоборств\w*|спорта))\b",
    re.IGNORECASE,
)

def sports_context_text(title: Any, description: Any) -> str:
    """Return vacancy text with a narrowly defined corporate-benefits list removed."""
    raw = f"{title or ''} {description or ''}"
    raw = _HTML_RE.sub(" ", raw)
    raw = _SPORT_BENEFIT_LIST_RE.sub(" ", raw)
    return _clean(raw)


# Профиль P1 получает приоритет только при наличии спортивного контекста.
# Слова «event» и «мероприятия» сами по себе спортивный профиль не включают.
_SPORT_RE = re.compile(
    r"\b(спортивн\w*\s+(?:проект\w*|мероприят\w*|клуб\w*|центр\w*|объект\w*|организац\w*|команд\w*|соревнован\w*|инфраструктур\w*|(?:и\s+)?(?:event|ивент)\w*|(?:маркетингов\w*\s+)?агентств\w*|партн[её]рств\w*|спонсорств\w*)|развити\w*\s+спорт\w*|"
    r"(?:спортивн\w*\s+федерац\w*|федерац\w*\s+(?:по\s+)?(?:футбол\w*|хокке\w*|теннис\w*|баскетбол\w*|волейбол\w*|легк\w*\s+атлетик\w*|плаван\w*|гимнастик\w*|единоборств\w*|спорта))|"
    r"турнир\w*|соревнован\w*|чемпионат\w*|спартакиад\w*|олимпиад\w*|первенств\w*|матч\w*|трениров\w*)\b",
    re.IGNORECASE,
)
# Generic mentions of checks or risks are common in project/operations roles.
# P3 requires an explicit security, compliance, or counterparty-screening context.
_SECURITY_RE = re.compile(
    r"безопасност\w*|security|охран\w*|режим\w*|"
    r"due\s+diligence|комплаенс|compliance|благонадежност\w*|"
    r"аффилированност\w*|рис\w*\s+(?:контрагент\w*|клиент\w*|поставщик\w*)|"
    r"провер\w*\s+(?:контрагент\w*|кандидат\w*|фл|юл|"
    r"физическ\w*\s+лиц|юридическ\w*\s+лиц)|"
    r"(?:служебн\w*|внутренн\w*)\s+провер\w*",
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
        (r"безопасност\w*|security|охран\w*|режим\w*|due\s+diligence|комплаенс|compliance|благонадежност\w*|аффилированност\w*|рис\w*\s+(?:контрагент\w*|клиент\w*|поставщик\w*)|провер\w*\s+(?:контрагент\w*|кандидат\w*|фл|юл|физическ\w*\s+лиц|юридическ\w*\s+лиц)|(?:служебн\w*|внутренн\w*)\s+провер\w*", 4),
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


_VACANCY_TOPIC_PATTERNS: dict[str, str] = {
    "sports_events": r"спортивн\w*\s+(?:проект\w*|мероприят\w*|команд\w*|соревнован\w*)|футбол\w*|хокке\w*|теннис\w*|баскетбол\w*|волейбол\w*|турнир\w*|соревнован\w*|чемпионат\w*|матч\w*|(?:спортивн\w*\s+федерац\w*|федерац\w*\s+(?:по\s+)?(?:футбол\w*|хокке\w*|теннис\w*|баскетбол\w*|волейбол\w*|легк\w*\s+атлетик\w*|плаван\w*|гимнастик\w*|единоборств\w*|спорта))",
    "sports_venues": r"спортивн\w*\s+(?:объект\w*|комплекс\w*|площадк\w*)|стадион\w*|арен\w*|ледов\w*\s+дворец\w*|venue|facility",
    "major_event": r"международн\w*|чемпионат\s+мира|финал|uefa|лига\s+чемпионов|крупн\w*\s+мероприят",
    "venue_preparation": r"подготовк\w*|готовност\w*|техническ\w*|монтаж\w*|демонтаж\w*|временн\w*\s+инфраструктур|тз|райдер",
    "contractors": r"подрядчик\w*|исполнител\w*|монтаж\w*|поставщик\w*",
    "team_management": r"управлен\w*\s+команд\w*|руководств\w*\s+сотрудник\w*|подчин\w*|управлен\w*\s+штат\w*",
    "corporate_clients": r"корпоративн\w*\s+клиент\w*|b2b|клиент\w*|account|аккаунт|customer",
    "partnerships": r"партн\w*|спонсор\w*|sponsorship",
    "negotiations": r"переговор\w*|коммерческ\w*\s+предложен\w*|презентац\w*|согласован\w*\s+услов",
    "proposals": r"коммерческ\w*\s+предложен\w*|презентац\w*",
    "warm_sales": r"входящ\w*|действующ\w*\s+клиент\w*|рекомендац\w*|партн\w*\s+канал|warm",
    "contracts": r"договор\w*|контракт\w*|contract",
    "client_service": r"сопровожд\w*\s+клиент\w*|клиентск\w*\s+сервис|поддержк\w*",
    "operations": r"операцион\w*|координац\w*|project|проект\w*|организац\w*|административ\w*",
    "executive_support": r"помощник\w*\s+руководител\w*|assistant|поддержк\w*\s+руководител\w*|в\s+отсутстви\w*\s+генеральн\w*\s+директор|заместител\w*\s+генеральн\w*\s+директор|замещен\w*\s+генеральн\w*\s+директор",
    "tenders": r"тендер\w*|закупк\w*|конкурс\w*",
    "due_diligence": r"due\s+diligence|комплаенс|compliance|рис\w*\s+(?:контрагент\w*|клиент\w*|поставщик\w*)|(?:оценк\w*\s+)?рисков\w*.{0,50}(?:контрагент\w*|кандидат\w*|поставщик\w*)|(?:контрагент\w*|кандидат\w*|поставщик\w*).{0,50}(?:оценк\w*\s+)?рисков\w*",
    "counterparty_checks": r"(?:провер\w*|верификац\w*|скрининг\w*).{0,50}(?:клиент\w*|контрагент\w*|поставщик\w*|физическ\w*\s+лиц|юридическ\w*\s+лиц)|(?:клиент\w*|контрагент\w*|поставщик\w*).{0,50}(?:провер\w*|верификац\w*|скрининг\w*|благонадежност\w*|аффилированност\w*|рис\w*)|рис\w*\s+(?:контрагент\w*|клиент\w*|поставщик\w*)|благонадежност\w*|аффилированност\w*",
    "documentation": r"документ\w*|делопроизвод\w*|отч[её]т\w*|регламент\w*|лна|документооборот",
    "hr_administration": r"кадр\w*\s+(?:делопроизводств\w*|администрирован\w*|оформлен\w*|уч[её]т\w*)|табел\w*|при[её]м\w*|прием\w*|увольнен\w*|отпуск\w*|воинск\w*|личн\w*\s+дел\w*|hr\s+administration",
    "hr_regulations": r"регламент\w*|лна|локальн\w*\s+норматив\w*|политик\w*",
    "process_design": r"создан\w*\s+систем\w*|выстраив\w*|внедрен\w*|регламент\w*|процесс\w*",
    "sports_organizations": r"хоккейный\w*\s+клуб|спортивн\w*\s+клуб\w*|спортивн\w*\s+организац\w*|(?:спортивн\w*\s+федерац\w*|федерац\w*\s+(?:по\s+)?(?:футбол\w*|хокке\w*|теннис\w*|баскетбол\w*|волейбол\w*|легк\w*\s+атлетик\w*|плаван\w*|гимнастик\w*|единоборств\w*|спорта))",
    "public_authorities": r"государственн\w*|фсб|министерств\w*|госорган\w*|военкомат\w*|гш\s+мо|государств\w*\s+структур",
    "stakeholder_coordination": r"руководител\w*\s+подразделен\w*|взаимодейств\w*|координац\w*|согласован\w*",
    "subsidiaries": r"дочерн\w*|дзо|групп\w*\s+компан\w*|холдинг\w*",
    "coordination": r"координац\w*|взаимодейств\w*|согласован\w*|исполнител\w*",
    "problem_solving": r"оперативн\w*|проблем\w*|нестандарт\w*|решен\w*\s+вопрос\w*|урегулирован\w*",
    "security_coordination": r"взаимодейств\w*\s+(?:по\s+вопросам\s+)?безопасност\w*|согласован\w*\s+(?:по\s+вопросам\s+)?безопасност\w*|фсб|госорган\w*|государственн\w*\s+структур",
    "approvals": r"согласован\w*|разрешен\w*|допуск\w*",
    "inspections": r"проверочн\w*\s+мероприят\w*|аудит\w*|ревиз\w*|инвентаризац\w*|провер\w*\s+(?:дочерн\w*|организац\w*|подразделен\w*)|оценк\w*\s+рисков",
    "reorganization": r"реорганизац\w*|оптимизац\w*|реструктуризац\w*",
    "project_coordination": r"проект\w*|контракт\w*|мониторинг\w*|координац\w*",
    "reporting": r"отч[её]т\w*|отч[её]тност\w*|взаиморасч[её]т\w*|закрывающ\w*",
    "independent_function": r"самостоятельн\w*|автономн\w*",
    "commercial_projects": r"коммерческ\w*|проект\w*|чек\w*|выручк\w*|клиент\w*",
    "client_scale": r"крупн\w*\s+клиент\w*|крупн\w*\s+компан\w*|корпорац\w*|газпром|ржд|росатом|средн\w*\s+чек",
    "media_operations": r"пресс.?центр|сми|медиа|broadcast|tv|телевизион\w*",
    "sponsors": r"спонсор\w*|фан.?зон\w*|бренд\w*|активац\w*",
    "event_scale": r"500\s*\+|более\s+500|свыше\s+500|масштаб\w*|количеств\w*\s+мероприят",
}


def _vacancy_topics(text: str) -> set[str]:
    topics = {
        topic
        for topic, pattern in _VACANCY_TOPIC_PATTERNS.items()
        if _has(pattern, text)
    }
    # Generic words (object, infrastructure, sponsors, international event)
    # must not activate sports facts without an explicit sports-domain anchor.
    if not _has(_SPORT_RE.pattern, text):
        topics.difference_update({
            "sports_events", "sports_venues", "major_event", "venue_preparation",
            "sports_organizations", "sponsors", "event_scale",
        })
    return topics


def _fact_relevance(
    fact: dict[str, Any],
    vacancy_topics: set[str],
    selected_profiles: set[str],
    primary_profile: str,
) -> tuple[int, list[str]]:
    profiles = set(fact.get("profiles") or [])
    if not profiles.intersection(selected_profiles):
        return 0, []

    # Clarification-only facts are never automatically promoted into a draft.
    if fact.get("confidence") == "clarify":
        return 0, []

    fact_topics = set(fact.get("relevance_tags") or [])
    matched_topics = sorted(fact_topics.intersection(vacancy_topics))
    if not matched_topics:
        return 0, []

    score = 3 * len(matched_topics)
    score += 2 if primary_profile in profiles else 1
    if fact.get("confidence") == "careful":
        score -= 1
    return max(score, 1), matched_topics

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
    raw_description = (
        vacancy.get("description")
        or vacancy.get("raw_text")
        or vacancy.get("body")
        or ""
    )
    description = _clean(raw_description)
    text = f"{title} {description}".strip()
    sport_text = sports_context_text(vacancy.get("title"), raw_description)

    has_sport = _has(_SPORT_RE.pattern, sport_text)
    has_event = _has(_EVENT_RE.pattern, sport_text)
    sports_federation_role = bool(_SPORT_FEDERATION_RE.search(sport_text))
    scores = _profile_scores(text)

    title_lower = title
    sports_partnership_role = (
        has_sport
        and _has(r"партнер\w*|партнёр\w*|спонсор\w*|sponsorship|account\s+manager|аккаунт", sport_text)
        and _has(r"account\s+manager|аккаунт|агент|agent", title_lower)
    )
    sports_branding_role = (
        has_sport
        and _has(r"руководител\w*.*(?:бренд|спонсор)|head.*(?:brand|sponsor)", title_lower)
    )
    sports_project_role = (
        has_sport
        and _has(r"спорт\w*\s+проект\w*|project\s+manager.*sport", title_lower)
    )
    sports_account_director = (
        has_sport
        and _has(r"account\s+director|директор\w*.*(?:клиент|аккаунт)", title_lower)
    )
    event_operations_role = (
        has_sport
        and has_event
        and _has(r"операционн\w*.*директор|event.*director|руководител\w*.*мероприят", title_lower)
        and _has(r"подрядчик\w*|смет\w*|договор\w*", sport_text)
    )

    # Сначала определяем ведущую функцию должности, а не просто самое частое слово.
    if not has_sport:
        scores["P1"] = 0

    if _has(r"безопасност\w*|security|охран\w*|режим\w*", title_lower):
        primary = "P3"
    elif has_sport and _has(_FACILITY_RE.pattern, text):
        primary = "P2"
    elif sports_partnership_role:
        primary = "P2"
    elif sports_branding_role or sports_project_role or sports_federation_role:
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
            or sports_project_role
            or _has(r"статист\w*|statistic", title_lower)
            or sports_federation_role
        )
    ) or event_operations_role
    if not p1_domain_match:
        scores["P1"] = 0
        if primary == "P1":
            primary = max(scores, key=lambda key: (scores[key], -int(key[1:])))
            if scores[primary] == 0:
                primary = "P5"
    if sports_partnership_role:
        scores["P2"] += 5
    if has_sport and not sports_partnership_role and _has(r"партнер\w*|партнёр\w*|спонсор\w*|sponsorship", sport_text):
        scores["P2"] += 5

    ranked = sorted(
        (profile for profile in scores if profile != primary),
        key=lambda profile: (-scores[profile], int(profile[1:])),
    )
    secondary = [profile for profile in ranked if scores[profile] > 0][:2]

    facts = list(facts_registry.get("facts") or [])
    selected_profiles = {primary, *secondary}
    vacancy_topics = _vacancy_topics(sport_text)
    ranked_facts = sorted(
        (
            (*_fact_relevance(fact, vacancy_topics, selected_profiles, primary), index, fact)
            for index, fact in enumerate(facts)
        ),
        key=lambda item: (-item[0], item[2]),
    )
    selected_facts = [
        {
            "id": fact.get("id", ""),
            "category": fact.get("category", ""),
            "text": fact.get("safe_wording") or fact.get("fact") or "",
            "confidence": fact.get("confidence", ""),
            "profiles": fact.get("profiles") or [],
            "matched_topics": matched_topics,
            "relevance_score": relevance,
        }
        for relevance, matched_topics, _, fact in ranked_facts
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
        "has_sport_context": bool(has_sport),
        "vacancy_topics": sorted(vacancy_topics),
        "selected_facts": selected_facts,
        "gaps": _identify_gaps(text, facts),
        "human_review_required": True,
    }
