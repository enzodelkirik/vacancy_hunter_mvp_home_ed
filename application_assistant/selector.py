from __future__ import annotations

import re
from typing import Any


_HTML_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")

# Профиль P1 получает приоритет только при наличии спортивного контекста.
# Слова «event» и «мероприятия» сами по себе спортивный профиль не включают.
_SPORT_RE = re.compile(
    r"\b(спорт\w*|sport\w*|футбол\w*|хокке\w*|теннис\w*|баскетбол\w*|"
    r"волейбол\w*|гандбол\w*|регби\w*|бокс\w*|гимнастик\w*|атлетик\w*|"
    r"федерац\w*|турнир\w*|соревнован\w*|чемпионат\w*|спартакиад\w*|"
    r"олимпиад\w*|матч\w*|стадион\w*|ледов\w*\s+дворец)\b",
    re.IGNORECASE,
)
_SPORT_NON_TARGET_RE = re.compile(
    r"\b(спортивн\w*\s+питан\w*|nutrition|покер\w*|poker|беттинг\w*|"
    r"букмекер\w*|казино\w*|sports?\s+nutrition|маркетинг\w*\s+продукт\w*)\b",
    re.IGNORECASE,
)
_SPORT_PROJECT_RE = re.compile(
    r"\b(спортивн\w*\s+проект\w*|проект\w*\s+в\s+сфер\w*\s+спорт\w*|"
    r"развит\w*\s+спорт\w*|sports?\s+projects?)\b",
    re.IGNORECASE,
)
_SPORT_COMPETITION_RE = re.compile(
    r"\b(федерац\w*|турнир\w*|соревнован\w*|чемпионат\w*|первенств\w*|"
    r"спартакиад\w*|олимпиад\w*|матч\w*|кубок\w*|лига\s+чемпионов|"
    r"спортивн\w*\s+сбор\w*)\b",
    re.IGNORECASE,
)
_SPORT_VENUE_RE = re.compile(
    r"\b(спортивн\w*\s+(?:объект\w*|комплекс\w*|центр\w*|площадк\w*|арен\w*)|"
    r"стадион\w*|ледов\w*\s+дворец|спорткомплекс\w*|спортплощадк\w*|"
    r"фитнес\w*\s+(?:клуб\w*|центр\w*))\b",
    re.IGNORECASE,
)
_SECURITY_RE = re.compile(
    r"безопасност\w*|security|охран\w*|режим\w*|контрагент\w*|"
    r"due\s+diligence|комплаенс|compliance|провер\w*|риск\w*",
    re.IGNORECASE,
)
_FACILITY_RE = _SPORT_VENUE_RE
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
        (r"спорт\w*\s+проект\w*|развит\w*\s+спорт\w*|федерац\w*|турнир\w*|соревнован\w*|чемпионат\w*|матч\w*", 5),
        (r"спортивн\w*\s+(?:мероприят\w*|событи\w*)", 1),
    ),
    "P2": (
        (r"спортивн\w*\s+(?:объект\w*|комплекс\w*|центр\w*|площадк\w*|арен\w*)|стадион\w*|ледов\w*\s+дворец", 5),
        (r"спортивн\w*\s+(?:спонсорств\w*|партнерств\w*|партнёрств\w*)", 3),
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


_VACANCY_TOPIC_PATTERNS: dict[str, str] = {
    "sports_events": r"спорт\w*\s+проект\w*|развит\w*\s+спорт\w*|футбол\w*|хокке\w*|теннис\w*|баскетбол\w*|волейбол\w*|федерац\w*|турнир\w*|соревнован\w*|чемпионат\w*|первенств\w*|матч\w*|кубок\w*|лига\s+чемпионов",
    "sports_venues": r"спортивн\w*\s+(?:объект\w*|комплекс\w*|центр\w*|площадк\w*|арен\w*)|стадион\w*|ледов\w*\s+дворец|спорткомплекс\w*|спортплощадк\w*",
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
    "due_diligence": r"due\s+diligence|комплаенс|compliance|оценк\w*\s+рисков|risk\s+assessment",
    "counterparty_checks": r"контрагент\w*|counterparty|due\s+diligence|провер\w*\s+(?:клиент\w*|контрагент\w*)|верификац\w*\s+клиент\w*|клиент\w*\s+верификац",
    "documentation": r"документ\w*|делопроизвод\w*|отч[её]т\w*|регламент\w*|лна|документооборот",
    "hr_administration": r"кадр\w*\s+(?:делопроизводств\w*|администрирован\w*|оформлен\w*|уч[её]т\w*)|табел\w*|при[её]м\w*|прием\w*|увольнен\w*|отпуск\w*|воинск\w*|личн\w*\s+дел\w*|hr\s+administration",
    "hr_regulations": r"регламент\w*|лна|локальн\w*\s+норматив\w*|политик\w*",
    "process_design": r"создан\w*\s+систем\w*|выстраив\w*|внедрен\w*|регламент\w*|процесс\w*",
    "sports_organizations": r"хоккейный\w*\s+клуб|спортивн\w*\s+клуб|федерац\w*|спортивн\w*\s+организац",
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
    return {
        topic
        for topic, pattern in _VACANCY_TOPIC_PATTERNS.items()
        if _has(pattern, text)
    }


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
    sport_fact_tags = {"sports_events", "sports_venues", "sports_organizations"}
    if fact_topics.intersection(sport_fact_tags) and not set(matched_topics).intersection(sport_fact_tags):
        return 0, []

    score = 3 * len(matched_topics)
    score += 2 if primary_profile in profiles else 1
    if fact.get("confidence") == "careful":
        score = min(score - 1, 2)
    if fact.get("id") == "UDM_008" and matched_topics:
        # Это опыт подготовки документов и участия в проверке, но не полноценный due diligence.
        score = min(score, 2)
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

    confirmed_tags = {
        tag
        for fact in facts
        if fact.get("confidence") == "confirmed"
        for tag in (fact.get("relevance_tags") or [])
    }
    if _has(r"due\s+diligence|проверк\w*\s+контрагент\w*|проверк\w*\s+(?:фл|юл)", text):
        if not {"counterparty_checks", "due_diligence"}.intersection(confirmed_tags):
            gaps.append({
                "code": "counterparty_due_diligence",
                "message": "Вакансия требует проверку контрагентов / due diligence; подтверждённого опыта полного цикла таких проверок в реестре нет.",
            })
    if _has(r"внутренн\w*\s+расследован\w*|служебн\w*\s+расследован\w*|служебн\w*\s+проверк\w*", text):
        if "internal_investigations" not in confirmed_tags:
            gaps.append({
                "code": "internal_investigations",
                "message": "В вакансии есть служебные проверки или расследования; такой опыт в реестре не подтверждён.",
            })
    if _has(r"\baml\b|\bkyc\b|санкционн\w*\s+комплаенс|\bofac\b", text):
        if not {"aml_kyc", "sanctions_compliance"}.intersection(confirmed_tags):
            gaps.append({
                "code": "aml_sanctions",
                "message": "Вакансия требует AML/KYC или санкционный комплаенс; подтверждённого профессионального опыта в реестре нет.",
            })
    if _has(r"руководител\w*.*служб\w*\s+безопасност\w*|директор\w*.*безопасност\w*|начальник\w*.*безопасност\w*", text):
        if "security_service_management" not in confirmed_tags:
            gaps.append({
                "code": "security_service_management",
                "message": "Вакансия предполагает руководство службой безопасности; подтверждённого опыта управления такой функцией в реестре нет.",
            })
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

    has_sport = _has(_SPORT_RE.pattern, text) and not _has(_SPORT_NON_TARGET_RE.pattern, text)
    has_event = _has(_EVENT_RE.pattern, text)
    has_sport_project = _has(_SPORT_PROJECT_RE.pattern, text)
    has_sport_competition = _has(_SPORT_COMPETITION_RE.pattern, text)
    has_sport_venue = _has(_SPORT_VENUE_RE.pattern, text)
    scores = _profile_scores(text)

    title_lower = title
    sports_partnership_role = (
        has_sport
        and _has(r"партнер\w*|партнёр\w*|спонсор\w*|sponsorship", text)
        and _has(r"account\s+(?:manager|director)|аккаунт|агент|agent|менеджер\w*\s+(?:спортивн\w*\s+)?партнерств", title_lower)
    )
    sports_branding_role = (
        has_sport
        and _has(r"руководител\w*.*(?:бренд|спонсор)|head.*(?:brand|sponsor)", title_lower)
    )
    sports_project_role = has_sport and (
        _has(r"спорт\w*\s+проект\w*|project\s+manager.*sport", title_lower)
        or has_sport_project
    )
    sports_account_director = (
        has_sport
        and _has(r"account\s+director|директор\w*.*(?:клиент|аккаунт)", title_lower)
    )
    event_operations_role = (
        has_sport
        and (has_sport_project or has_sport_competition)
        and has_event
        and _has(r"операционн\w*.*директор|event.*director|руководител\w*.*мероприят|руководител\w*.*проект", title_lower)
        and _has(r"подрядчик\w*|смет\w*|договор\w*", text)
    )

    # Сначала определяем ведущую функцию должности, а не просто самое частое слово.
    if not has_sport:
        scores["P1"] = 0

    if _has(r"безопасност\w*|security|охран\w*|режим\w*", title_lower):
        primary = "P3"
    elif has_sport and has_sport_venue:
        primary = "P2"
    elif sports_partnership_role:
        primary = "P2"
    elif sports_branding_role:
        primary = "P2"
    elif sports_project_role:
        primary = "P1"
    elif has_sport and (has_sport_project or has_sport_competition or sports_account_director or _has(r"статист\w*|statistic", title_lower)):
        primary = "P1"
    elif event_operations_role:
        primary = "P1"
    elif _has(r"account\s+(?:manager|director)|аккаунт|менеджер\w*\s+по\s+продаж|партн[её]рств|агент.*спонсор", title_lower):
        primary = "P4"
    elif _has(_P5_TITLE_RE.pattern, title_lower):
        primary = "P5"
    elif _has(_SECURITY_RE.pattern, text):
        primary = "P3"
    elif has_sport and has_sport_project:
        primary = "P1"
    else:
        ranked_by_score = sorted(scores, key=lambda key: (-scores[key], int(key[1:])))
        primary = ranked_by_score[0] if ranked_by_score and scores[ranked_by_score[0]] > 0 else None

    p1_domain_match = (
        has_sport
        and (
            (has_sport_project and not sports_branding_role)
            or has_sport_competition
            or sports_account_director
            or _has(r"статист\w*|statistic", title_lower)
        )
    ) or event_operations_role
    if not p1_domain_match:
        scores["P1"] = 0
    if sports_partnership_role or sports_branding_role:
        scores["P2"] += 5
    if has_sport and has_sport_venue:
        scores["P2"] += 3

    ranked = sorted(
        (profile for profile in scores if profile != primary),
        key=lambda profile: (-scores[profile], int(profile[1:])),
    )
    secondary = [profile for profile in ranked if scores[profile] > 0][:2]

    facts = list(facts_registry.get("facts") or [])
    selected_profiles = ({primary} if primary else set()) | set(secondary)
    vacancy_topics = _vacancy_topics(text)
    ranked_facts = sorted(
        (
            (*_fact_relevance(fact, vacancy_topics, selected_profiles, primary or ""), index, fact)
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
        "primary_resume_number": _PROFILE_TO_RESUME.get(primary),
        "secondary_profiles": secondary,
        "profile_scores": scores,
        "domain": "sports_event" if has_sport and has_event else "general",
        "vacancy_topics": sorted(vacancy_topics),
        "selected_facts": selected_facts,
        "gaps": _identify_gaps(text, facts),
        "human_review_required": True,
    }
