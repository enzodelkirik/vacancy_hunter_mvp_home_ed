from __future__ import annotations

import re
from typing import Any

from config import Settings


_HTML_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")

_MOSCOW_MO_RE = re.compile(
    r"\b(москва|московск\w*\s+област\w*|зеленоград|химки|мытищ\w*|королев|королёв|"
    r"балаших\w*|люберц\w*|одинцов\w*|красногорск|подольск|домодедово|реутов|долгопрудн\w*|"
    r"раменск\w*|жуковск\w*|истра|чехов|серпухов|клин|дмитров|ногинск|электросталь|видное|ивантеевк\w*)\b",
    re.IGNORECASE,
)
_ABROAD_CIS_RE = re.compile(
    r"\b(беларусь|минск|казахстан|алматы|астана|узбекистан|ташкент|армения|ереван|"
    r"грузия|тбилиси|азербайджан|баку|кыргызстан|бишкек|молдова|кишинев|таджикистан|душанбе|"
    r"снг|оаэ|дубай|абу-даби|кипр|европ\w*|зарубеж\w*|пхукет)\b",
    re.IGNORECASE,
)
_DECREE_RE = re.compile(
    r"\b(декретн\w*\s+ставк\w*|на\s+период\s+отсутствия\s+основного\s+работника|"
    r"на\s+время\s+декрет\w*|на\s+период\s+отпуска\s+по\s+уходу)\b",
    re.IGNORECASE,
)

# Спорт — приоритет №1. Общие слова «ивент/event/мероприятие» сами по себе
# не доказывают спортивный контекст и не должны давать спортивный бонус.
_SPORT_CORE_RE = re.compile(
    r"\b(спорт\w*|федерац\w*|турнир\w*|соревнован\w*|чемпионат\w*|"
    r"спартакиад\w*|олимпиад\w*|первенств\w*|матч\w*|трениров\w*)\b",
    re.IGNORECASE,
)
# Строгий отраслевой якорь: одиночное упоминание спорта не делает вакансию спортивной.
_SPORT_DOMAIN_ANCHOR_RE = re.compile(
    r"\b(спортивн\w*\s+(?:проект\w*|мероприят\w*|клуб\w*|центр\w*|объект\w*|организац\w*|команд\w*|соревнован\w*|инфраструктур\w*|(?:и\s+)?(?:event|ивент)\w*|(?:маркетингов\w*\s+)?агентств\w*|партн[её]рств\w*|спонсорств\w*)|развити\w*\s+спорт\w*|"
    r"(?:спортивн\w*\s+федерац\w*|федерац\w*\s+(?:по\s+)?(?:футбол\w*|хокке\w*|теннис\w*|баскетбол\w*|волейбол\w*|легк\w*\s+атлетик\w*|плаван\w*|гимнастик\w*|единоборств\w*|спорта))|"
    r"турнир\w*|соревнован\w*|чемпионат\w*|спартакиад\w*|олимпиад\w*|первенств\w*|матч\w*|трениров\w*)\b",
    re.IGNORECASE,
)
_NON_SPORT_EVENT_CONTEXT_RE = re.compile(
    r"\b(омон|склад\w*|\bпнр\b|\bэом\b|\bсмр\b|тепловой\s+энерг\w*|строительн\w*\s+контрол\w*|"
    r"кабел\w*|электромонт\w*|пусконаладочн\w*)\b",
    re.IGNORECASE,
)

# Госструктуры и квазигос: нейтрально-позитивно (без автоматического штрафа за «гос»)
_GOV_QUASI_RE = re.compile(
    r"\b(государственн\w*|госкорпорац\w*|минспорт\w*|ведомств\w*|межведомственн\w*|"
    r"администрац\w*|правительств\w*|муниципальн\w*|бюджетн\w*\s+учрежден\w*|фонд\w*|грант\w*|нацпроект\w*)\b",
    re.IGNORECASE,
)

# Магниты и антимагниты
_MAGNET_RE = re.compile(
    r"\b(координац\w*|подрядчик\w*|регламент\w*|бизнес-процесс\w*|процесс\w*|kpi|кпэ|smart|"
    r"контрагент\w*|благонадежност\w*|аффилированност\w*|due\s+diligence|риск\w*|"
    r"аналитик\w*|отчетност\w*|управленческ\w*\s+отчетност\w*|\bии\b|нейросет\w*|\bllm\b|автоматизац\w*)\b",
    re.IGNORECASE,
)
_ANTIMAGNET_RE = re.compile(
    r"\b(холодн\w*\s+звонк\w*|поиск\s+клиент\w*\s+с\s+нуля|привлечен\w*\s+клиент\w*\s+с\s+нуля|"
    r"кадров\w*\s+делопроизводств\w*|\bкдп\b|бухгалтерск\w*\s+учет\w*|главн\w*\s+бухгалтер\w*|"
    r"поиск\s+поставщик\w*|хозснабжен\w*|\bахо\b)",
    re.IGNORECASE,
)

# Безопасность: проверки ФЛ/ЮЛ и рисков vs физ.охрана/ЧОП/СКУД/КПП, ИБ, СОТ/ПБ, погоны/МВД/ФСБ и санкционка/английский
_DUE_DILIGENCE_RISK_RE = re.compile(
    r"\b(проверк\w*\s+контрагент\w*|проверк\w*\s+(?:фл|юл|физическ\w*\s+лиц|юридическ\w*\s+лиц)|"
    r"благонадежност\w*|аффилированност\w*|служебн\w*\s+проверк\w*|внутренн\w*\s+проверк\w*|оценк\w*\s+риск\w*)\b",
    re.IGNORECASE,
)
_PHYSICAL_SEC_RE = re.compile(
    r"\b(физическ\w*\s+безопасност\w*|\bчоп\b|\bкпп\b|\bскуд\b|\bучо\b|\bлко\b|охран\w*|пропускн\w*\s+режим\w*)\b",
    re.IGNORECASE,
)
_INFO_SEC_RE = re.compile(
    r"\b(информационн\w*\s+безопасност\w*|инфосек|infosec|\bdlp\b|\bsiem\b|кибербезопасност\w*)\b",
    re.IGNORECASE,
)
_HSE_SEC_RE = re.compile(
    r"\b(охрана\s+труд\w*|\bсот\b|промышленн\w*\s+безопасност\w*|пожарн\w*\s+безопасност\w*|\bпб\b|"
    r"экологическ\w*\s+безопасност\w*|допуск\w*\s+по\s+электробезопасност\w*|удостоверен\w*\s+по\s+охране\s+труд\w*)\b",
    re.IGNORECASE,
)
_LAW_ENFORCEMENT_RE = re.compile(
    r"\b(опыт\s+(?:служб\w*|работ\w*)\s+в\s+(?:мвд|фсб|ск|прокуратур\w*|правоохранительн\w*\s+орган\w*)|"
    r"бывш\w*\s+сотрудник\w*\s+(?:мвд|фсб|правоохранительн\w*)|служба\s+в\s+органах|в\s+погонах)\b",
    re.IGNORECASE,
)
_SANCTIONS_COMPLIANCE_RE = re.compile(
    r"\b(санкционн\w*\s+комплаенс|sanctions\s+compliance|ofac)\b",
    re.IGNORECASE,
)
_LANGUAGE_RISK_RE = re.compile(
    r"\b(свободн\w*\s+владен\w*\s+английск\w*|fluent\s+english|"
    r"upper-?intermediate\s+english|английск\w*\s+язык\w*\s+не\s+ниже\s+(?:b2|c1)|"
    r"английск\w*\s+(?:b2|c1)|уровень\s+английск\w*\s+(?:b2|c1))\b",
    re.IGNORECASE,
)

# Позиции и линейность
_CALL_CENTER_RE = re.compile(
    r"\b(колл?-?центр\w*|контактн\w*\s+центр\w*|прием\w*\s+заявок|входящ\w*\s+(?:звонк\w*|продаж\w*)|лини\w*\s+поддержк\w*)\b",
    re.IGNORECASE,
)
_MGMT_COORD_RE = re.compile(
    r"\b(операционн\w*\s+директор|\bcoo\b|исполнительн\w*\s+директор|руководител\w*\s+направлени\w*|"
    r"руководител\w*\s+проект\w*|руководител\w*\s+отдел\w*|заместител\w*\s+генеральн\w*\s+директор\w*|"
    r"регламент\w*|бизнес-процесс\w*|координац\w*|подрядчик\w*|управленческ\w*\s+отчетност\w*)\b",
    re.IGNORECASE,
)
_JUNIOR_SALES_RE = re.compile(
    r"\b(план\s+продаж\w*|активн\w*\s+продаж\w*|холодн\w*\s+звонк\w*|лидогенерац\w*)\b",
    re.IGNORECASE,
)

# Domain anchors prevent generic management/process vocabulary from making an
# unrelated job look like a strong match for one of the five target profiles.
_PROFILE_DOMAIN_ANCHORS = {
    "P1": re.compile(
        r"\b(спортивн\w*\s+(?:проект\w*|мероприят\w*|клуб\w*|центр\w*|объект\w*|организац\w*|команд\w*)|федерац\w*|турнир\w*|соревнован\w*|чемпионат\w*)\b",
        re.IGNORECASE,
    ),
    "P2": re.compile(
        r"\b(спортивн\w*\s+(?:объект\w*|комплекс\w*|центр\w*|площадк\w*)|стадион\w*|арен\w*|ледов\w*\s+дворец\w*|фитнес\w*\s+(?:клуб\w*|центр\w*)|спонсорств\w*|партнерств\w*|партнёрств\w*)\b",
        re.IGNORECASE,
    ),
    "P3": re.compile(
        r"\b(контрагент\w*|due\s+diligence|благонадежност\w*|аффилированност\w*|кадров\w*\s+безопасност\w*|проверк\w*\s+кандидат\w*|верификац\w*\s+клиент\w*|проверк\w*\s+(?:фл|юл)|комплаенс\w*|compliance|aml|kyc|оценк\w*\s+риск\w*|служебн\w*\s+проверк\w*)\b",
        re.IGNORECASE,
    ),
    "P4": re.compile(
        r"\b(партнер\w*|партнёр\w*|спонсор\w*|ключев\w*\s+клиент\w*|корпоративн\w*\s+клиент\w*|\bb2b\b|key\s+account|переговор\w*\s+с\s+партнер\w*)\b",
        re.IGNORECASE,
    ),
    "P5": re.compile(
        r"\b(руководител\w*\s+проект\w*|управлен\w*\s+проект\w*|project\s+manager|операционн\w*\s+управлен\w*|координац\w*\s+подразделен\w*|бизнес-процесс\w*|регламент\w*|внедрен\w*\s+(?:изменен\w*|процесс\w*|систем\w*))\b",
        re.IGNORECASE,
    ),
}
_EXP_1_3_RE = re.compile(
    r"\b(от\s+1\s+до\s+3|1[\s–-]+3\s*(?:лет|года)|опыт\s+работы\s+от\s+1\s+года)\b",
    re.IGNORECASE,
)
_GREEN_ZONE_RE = re.compile(
    r"\b(координац\w*|подрядчик\w*|регламент\w*|процесс\w*|kpi|кпэ|smart|"
    r"контрагент\w*|комплаенс\w*|compliance|риск\w*|аналитик\w*|"
    r"мероприят\w*|ивент\w*|event|площадк\w*|объект\w*|спорт\w*|ии|нейросет\w*)\b",
    re.IGNORECASE,
)
_VAGUE_NO_LEVERS_RE = re.compile(
    r"\b(многозадачност\w*|стрессоустойчивост\w*|любые\s+задач\w*|поручен\w*\s+руководител\w*)\b",
    re.IGNORECASE,
)
_BANK_FX_COMPLIANCE_RE = re.compile(
    r"\b(115-фз|aml|kyc|международн\w*\s+платеж\w*|валютн\w*\s+контрол\w*|банковск\w*\s+операц\w*\s+и\s+вэд)\b",
    re.IGNORECASE,
)
_SPORT_RETAIL_RE = re.compile(
    r"\b(директор\s+спортивн\w*\s+магазин\w*|спортивн\w*\s+магазин\w*)\b",
    re.IGNORECASE,
)
_RESTAURANT_NON_SPORT_RE = re.compile(
    r"\b(ресторан\w*|караоке|кафе|пиццери\w*|общепит\w*|су-?шеф|официант\w*)\b",
    re.IGNORECASE,
)
_RELOC_OR_TRAVEL_RE = re.compile(
    r"\b(релокац\w*|переезд\w*|командировк\w*|разъездн\w*)\b",
    re.IGNORECASE,
)

DEFAULT_PROFILE_SKILLS: dict[str, list[str]] = {
    "P1": [
        "спортивные проекты",
        "организация мероприятий",
        "турниры и соревнования",
        "работа с федерациями",
        "спортивные клубы",
        "координация подрядчиков",
        "регламенты и процессы",
        "бюджет и сметы",
        "kpi / kpi-отчётность",
        "аналитика и отчётность",
    ],
    "P2": [
        "спортивные объекты",
        "управление площадками",
        "эксплуатация и аренда",
        "спонсорство и партнёрства",
        "коммерческие переговоры",
        "согласование договоров",
        "координация подрядчиков",
        "инфраструктура и регламенты",
    ],
    "P3": [
        "проверка контрагентов",
        "проверка фл и юл",
        "благонадёжность и аффилированность",
        "due diligence",
        "оценка рисков",
        "контур.фокус / спарк / базы данных",
        "служебные проверки",
        "аналитические справки",
        "регламенты и комплаенс",
        "ии-инструменты",
    ],
    "P4": [
        "развитие партнёрств",
        "партнёрская сеть",
        "ключевые клиенты (b2b / корпоративные)",
        "переговоры с лпр",
        "сопровождение сделок",
        "договоры и согласования",
        "презентации и коммерческие предложения",
        "аналитика и отчётность",
    ],
    "P5": [
        "операционное управление",
        "координация процессов",
        "регламенты и стандарты",
        "smart и kpi",
        "управление проектами",
        "контроль сроков и подрядчиков",
        "взаимодействие подразделений",
        "аналитика и отчётность",
        "ии-инструменты",
    ],
}

SKILL_PATTERNS: dict[str, str] = {
    "спортивные проекты": r"\bспорт\w*\s+проект\w*|\bспортивн\w*",
    "организация мероприятий": r"\bмероприят\w*|\bивент\w*|\bevent\w*",
    "турниры и соревнования": r"\bтурнир\w*|\bсоревнован\w*|\bчемпионат\w*|\bсбор\w*",
    "работа с федерациями": r"\bфедерац\w*|\bассоциац\w*|\bлиг\w*",
    "спортивные клубы": r"\bклуб\w*|\bспортивн\w*\s+центр\w*",
    "спортивные объекты": r"\bспортивн\w*\s+объект\w*|\bарен\w*|\bстадион\w*|\bкомплекс\w*",
    "управление площадками": r"\bплощадк\w*|\bобъект\w*|\bуправлен\w*\s+объект\w*",
    "эксплуатация и аренда": r"\bэксплуатац\w*|\bаренд\w*|\bинфраструктур\w*",
    "спонсорство и партнёрства": r"\bспонсор\w*|\bпартнерств\w*|\bпартнёрств\w*",
    "коммерческие переговоры": r"\bпереговор\w*|\bкоммерческ\w*",
    "согласование договоров": r"\bдоговор\w*|\bсогласован\w*|\bконтракт\w*",
    "координация подрядчиков": r"\bкоординац\w*|\bподрядчик\w*|\bсубподрядчик\w*",
    "регламенты и процессы": r"\bрегламент\w*|\bбизнес-процесс\w*|\bпроцесс\w*",
    "бюджет и сметы": r"\bбюджет\w*|\bсмет\w*|\bфинанс\w*|\bплан-факт\w*",
    "kpi / kpi-отчётность": r"\bkpi\b|\bкпэ\b|\bsmart\b",
    "аналитика и отчётность": r"\bаналитик\w*|\bотчетност\w*|\bотчётност\w*|\bотчет\w*|\bотчёт\w*",
    "инфраструктура и регламенты": r"\bинфраструктур\w*|\bрегламент\w*",
    "проверка контрагентов": r"\bпроверк\w*\s+контрагент\w*|\bконтрагент\w*",
    "проверка фл и юл": r"\bпроверк\w*\s+(?:фл|юл|физическ\w*\s+лиц|юридическ\w*\s+лиц)|\bфл\b|\bюл\b",
    "благонадёжность и аффилированность": r"\bблагонадежност\w*|\bблагонадёжност\w*|\bаффилированност\w*",
    "due diligence": r"\bdue\s+diligence\b|\bдью\s+дилидженс\b",
    "оценка рисков": r"\bриск\w*|\bоценк\w*\s+риск\w*|\bуправлен\w*\s+риск\w*",
    "контур.фокус / спарк / базы данных": r"\bконтур\w*|\bфокус\b|\bспарк\b|\bкронос\b|\bсбис\b|\bбаз\w*\s+данн\w*",
    "служебные проверки": r"\bслужебн\w*\s+проверк\w*|\bвнутренн\w*\s+проверк\w*|\bрасследован\w*",
    "аналитические справки": r"\bсправк\w*|\bзаключен\w*|\bаналитическ\w*",
    "регламенты и комплаенс": r"\bкомплаенс\b|\bcompliance\b|\bрегламент\w*",
    "ии-инструменты": r"\bии\b|\bнейросет\w*|\bllm\b|\bchatgpt\b|\bавтоматизац\w*",
    "развитие партнёрств": r"\bразвит\w*\s+партнер\w*|\bразвит\w*\s+партнёр\w*|\bпартнер\w*|\bпартнёр\w*",
    "партнёрская сеть": r"\bпартнерск\w*\s+сет\w*|\bпартнёрск\w*\s+сет\w*",
    "ключевые клиенты (b2b / корпоративные)": r"\bключев\w*\s+клиент\w*|\bкорпоративн\w*|\bb2b\b|\bkam\b|\bkey\s+account\b",
    "переговоры с лпр": r"\bпереговор\w*|\bлпр\b|\bлвпр\b",
    "сопровождение сделок": r"\bсопровожден\w*|\bсдел\w*",
    "договоры и согласования": r"\bдоговор\w*|\bсогласован\w*",
    "презентации и коммерческие предложения": r"\bпрезентац\w*|\bкоммерческ\w*\s+предложен\w*|\bкп\b",
    "операционное управление": r"\bоперационн\w*\s+управлен\w*|\bоперационн\w*\s+директор\w*|\bcoo\b",
    "координация процессов": r"\bкоординац\w*|\bпроцесс\w*",
    "регламенты и стандарты": r"\bрегламент\w*|\bстандарт\w*",
    "smart и kpi": r"\bsmart\b|\bkpi\b|\bкпэ\b",
    "управление проектами": r"\bуправлен\w*\s+проект\w*|\bруководител\w*\s+проект\w*|\bproject\s+manager\b",
    "контроль сроков и подрядчиков": r"\bсрок\w*|\bподрядчик\w*|\bконтрол\w*",
    "взаимодействие подразделений": r"\bвзаимодейств\w*|\bподразделен\w*",
}


def analyze_profile_skills(profile: dict[str, Any], full_text: str) -> dict[str, Any]:
    p_code = str(profile.get("code") or "")
    configured_skills = profile.get("skills")
    skills = (
        [str(s).strip() for s in configured_skills if str(s).strip()]
        if isinstance(configured_skills, list) and configured_skills
        else DEFAULT_PROFILE_SKILLS.get(p_code, [])
    )
    if not skills:
        return {
            "match_pct": 0,
            "matched_skills": [],
            "missing_skills": [],
            "summary": "",
        }

    matched: list[str] = []
    missing: list[str] = []
    for sk in skills:
        key_l = sk.lower()
        pat = SKILL_PATTERNS.get(key_l) or (
            r"\b" + re.escape(key_l.split(" (")[0].strip()) + r"\w*"
        )
        if re.search(pat, full_text, flags=re.IGNORECASE):
            matched.append(sk)
        else:
            missing.append(sk)

    match_pct = int(round((len(matched) / len(skills)) * 100))
    label = p_code or str(profile.get("name") or "")
    summary = (
        f"Навыки {label}: {match_pct}% ({len(matched)}/{len(skills)})"
        f" | совпали: {', '.join(matched[:5]) or 'нет'}"
    )
    if missing:
        summary += f" | пробелы: {', '.join(missing[:3])}"

    return {
        "match_pct": match_pct,
        "matched_skills": matched,
        "missing_skills": missing,
        "summary": summary,
    }


def _strip_html(text: str | None) -> str:
    if not text:
        return ""
    cleaned = _HTML_TAG_RE.sub(" ", text)
    return _SPACE_RE.sub(" ", cleaned).strip().lower()


def _get_description_raw(vacancy: dict[str, Any]) -> str:
    for key in ("description", "raw_text", "body", "snippet_text"):
        val = vacancy.get(key)
        if isinstance(val, str) and val.strip():
            return val
    return ""


def _extract_snippets(desc_raw: str) -> tuple[str, str]:
    clean = _HTML_TAG_RE.sub(" ", str(desc_raw or ""))
    lines = [_SPACE_RE.sub(" ", ln).strip() for ln in clean.splitlines() if _SPACE_RE.sub(" ", ln).strip()]
    duties: list[str] = []
    reqs: list[str] = []
    mode = ""
    for ln in lines:
        low = ln.lower()
        if re.search(r"^(обязанност\w*|задач\w*|функционал\w*)", low):
            mode = "duties"
            ln_clean = re.sub(r"^(обязанност\w*|задач\w*|функционал\w*)\s*:?\s*", "", ln, flags=re.IGNORECASE).strip()
            if ln_clean:
                duties.append(ln_clean)
            continue
        if re.search(r"^(требован\w*|пожелан\w*|ожидани\w*)", low):
            mode = "reqs"
            ln_clean = re.sub(r"^(требован\w*|пожелан\w*|ожидани\w*)\s*:?\s*", "", ln, flags=re.IGNORECASE).strip()
            if ln_clean:
                reqs.append(ln_clean)
            continue
        if re.search(r"^(услов\w*|мы\s+предлага\w*|что\s+предлага\w*)", low):
            mode = ""
            continue
        if mode == "duties" and len(duties) < 3:
            duties.append(ln)
        elif mode == "reqs" and len(reqs) < 3:
            reqs.append(ln)

    if not duties and lines:
        duties = lines[:2]
    if not reqs and len(lines) > 2:
        reqs = lines[2:4]

    return " | ".join(duties)[:240], " | ".join(reqs)[:240]


def _compile_pattern(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern.strip(), re.IGNORECASE)


def _extract_city_strict(vacancy: dict[str, Any]) -> str:
    for field in ("city", "area", "raw_area", "address"):
        val = vacancy.get(field)
        if isinstance(val, str) and val.strip():
            cleaned = _SPACE_RE.sub(" ", val.replace("\xa0", " ")).strip()
            first = re.split(r"[,;/|]", cleaned, maxsplit=1)[0].strip()
            first = re.sub(r"\s*\([^)]*\)\s*$", "", first).strip()
            first = re.sub(
                r"^(?:пос[её]лок\s+городского\s+типа|пгт|р\.?\s*п\.?|пос[её]лок|пос\.|г\.|город|д\.|деревня|с\.|село)\s+",
                "",
                first,
                flags=re.IGNORECASE,
            )
            if first:
                return first.strip(" .")
    return "не указан"


def _detect_format(schedule_raw: str, employment_raw: str, full_text: str) -> str:
    src = f"{schedule_raw} {employment_raw} {full_text}".lower()
    if re.search(r"\b(разъездн\w*|в\s+полях|полевой\s+формат)\b", src):
        return "разъездной"
    if re.search(r"\b(гибрид\w*|частично\s+удаленн\w*|частично\s+удалённ\w*)\b", src):
        return "гибрид"
    if re.search(r"\b(удаленн\w*|удалённ\w*|remote|из\s+дома)\b", src):
        return "удалёнка"
    if re.search(r"\b(офис\w*|на\s+территории\s+работодател\w*|полный\s+день)\b", src):
        return "офис"
    return ""


def _normalize_experience(exp_raw: str, full_text: str) -> str:
    src = f"{exp_raw} {full_text}".lower()
    if re.search(r"\b(более\s+6|от\s+6\s+лет|6\+\s*лет)\b", src):
        return "более 6"
    if re.search(r"\b(от\s+3\s+до\s+6|3[\s–-]+6\s*(?:лет|года))\b", src):
        return "3–6"
    if re.search(r"\b(от\s+1\s+до\s+3|1[\s–-]+3\s*(?:лет|года))\b", src):
        return "1–3"
    return _SPACE_RE.sub(" ", str(exp_raw or "")).strip()


def _zone_label(zone_code: str) -> str:
    return {
        "moscow_mo": "Москва/МО",
        "regions_rf": "Регионы РФ",
        "abroad_cis": "Зарубежье/СНГ",
    }.get(zone_code, "Регионы РФ")


def _detect_zone_code(city_label: str, currency: str) -> str:
    city_l = (city_label or "").strip().lower()
    if city_l and city_l != "не указан":
        if _MOSCOW_MO_RE.search(city_l):
            return "moscow_mo"
        if _ABROAD_CIS_RE.search(city_l) or currency.upper() in ("USD", "$", "EUR", "€"):
            return "abroad_cis"
        return "regions_rf"
    if currency.upper() in ("USD", "$", "EUR", "€"):
        return "abroad_cis"
    return "regions_rf"


def _estimate_net_salary_rub(vacancy: dict[str, Any], zone_label: str) -> tuple[float | None, str, str]:
    s_from = vacancy.get("salary_from")
    s_to = vacancy.get("salary_to")
    raw_salary = str(vacancy.get("salary") or "")
    currency = str(vacancy.get("salary_currency") or "").upper()
    gross = vacancy.get("salary_gross")

    val: float | None = None
    # When a salary range is provided, score it by the guaranteed lower
    # bound rather than the midpoint or advertised maximum.
    if isinstance(s_from, (int, float)) and s_from > 0:
        val = float(s_from)
    elif isinstance(s_to, (int, float)) and s_to > 0:
        # An upper bound is not a guaranteed salary floor.
        return None, f"[указана только верхняя граница: до {int(s_to):,}]".replace(",", " "), zone_label

    if val is None:
        return None, "[гарантированная нижняя граница зарплаты не указана]", zone_label

    if currency in ("USD", "$") or "$" in raw_salary or "USD" in raw_salary.upper():
        val *= 95.0
    elif currency in ("EUR", "€") or "€" in raw_salary or "EUR" in raw_salary.upper():
        val *= 103.0

    if gross is True or "до вычета" in raw_salary.lower() or "gross" in raw_salary.lower():
        val *= 0.87

    return round(val, 0), f"~{int(round(val)):,} ₽ net".replace(",", " "), zone_label


def _clamp_0_100(value: float) -> float:
    return round(max(0.0, min(100.0, value)), 1)


def _legacy_score_vacancy(
    vacancy: dict[str, Any],
    config: Settings,
    stopwords: set[str] | None = None,
) -> dict[str, Any]:
    title_raw = str(vacancy.get("title") or "")
    desc_raw = _get_description_raw(vacancy)
    schedule_raw = str(vacancy.get("schedule") or "")
    employment_raw = str(vacancy.get("employment") or "")
    exp_raw = str(vacancy.get("experience") or "")

    has_description = bool(desc_raw.strip())
    title = _strip_html(title_raw)
    desc = _strip_html(desc_raw)
    city_label = _extract_city_strict(vacancy)
    full_text = f"{title}\n{city_label.lower()}\n{desc}".strip()
    sport_text = sports_context_text(title_raw, desc_raw)

    work_format = _detect_format(schedule_raw, employment_raw, full_text)
    exp_norm = _normalize_experience(exp_raw, full_text)
    is_decree = bool(_DECREE_RE.search(full_text))

    currency = str(vacancy.get("salary_currency") or "")
    zone_code = _detect_zone_code(city_label, currency)
    zone_label = _zone_label(zone_code)
    est_net_rub, salary_label, zone_label = _estimate_net_salary_rub(vacancy, zone_label)

    search_cfg = config.search
    scoring_cfg = config.scoring

    msk_min = float(search_cfg.get("min_salary_moscow_mo", 200000))
    reg_min = float(search_cfg.get("min_salary_regions_rf", 300000))
    cis_min = float(search_cfg.get("min_salary_cis", 450000))

    common_bonus = 0.0
    common_penalty = 0.0

    meta_parts: list[str] = [f"город: {city_label}", f"зона: {zone_label}"]
    if work_format:
        meta_parts.append(f"формат: {work_format}")
    if exp_norm:
        meta_parts.append(f"опыт: {exp_norm}")
    if is_decree:
        meta_parts.append("[декрет]")

    dup_count = int(vacancy.get("duplicate_count") or 0)
    if dup_count > 0:
        meta_parts.append(f"[дублей: {dup_count}]")

    reasons: list[str] = [*meta_parts, f"з/п: {salary_label}"]

    if not has_description:
        no_desc_pen = float(scoring_cfg.get("missing_description_penalty", 14.0))
        common_penalty += no_desc_pen
        reasons.append(f"[описание не загружено] (-{no_desc_pen:g})")

    if est_net_rub is not None:
        if zone_code == "moscow_mo":
            if est_net_rub >= msk_min:
                common_bonus += 15.0
                reasons.append(f"з/п проходит порог Москва/МО {int(msk_min):,} ₽ net (+15)".replace(",", " "))
            else:
                msk_pen = float(scoring_cfg.get("moscow_below_threshold_penalty", 14.0))
                low_th = float(scoring_cfg.get("moscow_low_salary_threshold", 150000.0))
                extra_low = float(scoring_cfg.get("moscow_low_salary_extra_penalty", 10.0))
                if est_net_rub < low_th:
                    total_msk_pen = msk_pen + extra_low
                    common_penalty += total_msk_pen
                    reasons.append(
                        f"з/п существенно ниже порога Москва/МО ({int(est_net_rub):,} < {int(low_th):,} ₽ net) (-{total_msk_pen:g})".replace(",", " ")
                    )
                else:
                    common_penalty += msk_pen
                    reasons.append(f"з/п ниже порога Москва/МО {int(msk_min):,} ₽ net (-{msk_pen:g})".replace(",", " "))
        elif zone_code == "regions_rf":
            if est_net_rub >= reg_min:
                common_bonus += 15.0
                reasons.append(f"з/п проходит порог Регионы РФ {int(reg_min):,} ₽ net (+15)".replace(",", " "))
            else:
                reg_pen = float(scoring_cfg.get("region_below_threshold_penalty", 28.0))
                common_penalty += reg_pen
                reasons.append(f"з/п ниже порога Регионы РФ {int(reg_min):,} ₽ net (-{reg_pen:g})".replace(",", " "))
        else:
            if est_net_rub >= cis_min:
                common_bonus += 15.0
                reasons.append(f"з/п проходит порог Зарубежье/СНГ {int(cis_min):,} ₽ net (+15)".replace(",", " "))
            else:
                cis_pen = float(scoring_cfg.get("cis_below_threshold_penalty", 18.0))
                common_penalty += cis_pen
                reasons.append(f"з/п ниже порога Зарубежье/СНГ {int(cis_min):,} ₽ net (-{cis_pen:g})".replace(",", " "))
    else:
        no_sal_pen = float(scoring_cfg.get("missing_salary_penalty", 7.0))
        common_penalty += no_sal_pen
        reasons.append(f"[з/п не указана] (-{no_sal_pen:g})")

    has_reloc_or_travel = bool(_RELOC_OR_TRAVEL_RE.search(full_text))
    if zone_code == "regions_rf":
        if work_format == "удалёнка" or has_reloc_or_travel:
            common_bonus += 5.0
            reasons.append("Регионы РФ: удалёнка/релокация/поездки (+5)")
        else:
            reg_loc_pen = float(scoring_cfg.get("region_no_remote_reloc_penalty", 9.0))
            common_penalty += reg_loc_pen
            reasons.append(f"Регионы РФ без удалёнки/релокации/поездок (-{reg_loc_pen:g})")
    elif zone_code == "abroad_cis" and (work_format == "удалёнка" or has_reloc_or_travel):
        common_bonus += 6.0
        reasons.append("Зарубежье/СНГ: удалёнка/релокация/поездки (+6)")

    # Спорт — приоритет №1 (без ложного срабатывания на стройке/силовиках/складе)
    sport_hits = len(_SPORT_CORE_RE.findall(sport_text))
    if (
        sport_hits
        and _SPORT_DOMAIN_ANCHOR_RE.search(sport_text)
        and not _NON_SPORT_EVENT_CONTEXT_RE.search(full_text)
    ):
        sport_bonus = min(14.0, round(sport_hits * 3.0, 1))
        common_bonus += sport_bonus
        reasons.append(f"спорт/мероприятия приоритет №1 (+{sport_bonus:g})")

    if _GOV_QUASI_RE.search(full_text):
        common_bonus += 4.0
        reasons.append("гос/квазигос контур (+4)")

    magnet_hits = len(_MAGNET_RE.findall(full_text))
    if magnet_hits:
        mag_bonus = min(10.0, round(magnet_hits * 1.4, 1))
        common_bonus += mag_bonus
        reasons.append(f"магниты процессов/аналитики/ИИ (+{mag_bonus:g})")

    if _ANTIMAGNET_RE.search(full_text):
        common_penalty += 11.0
        reasons.append("антимагнит (холодные продажи/КДП/бухучёт/хозснабжение-АХО) (-11)")

    has_mgmt_coord = bool(_MGMT_COORD_RE.search(full_text))
    if _DUE_DILIGENCE_RISK_RE.search(full_text):
        common_bonus += 6.0
        reasons.append("проверки контрагентов/ФЛ/ЮЛ и риски (+6)")

    if _PHYSICAL_SEC_RE.search(full_text) and not has_mgmt_coord:
        common_penalty += 12.0
        reasons.append("физ.безопасность/охрана/КПП без упр.контура (-12)")

    if _INFO_SEC_RE.search(full_text) and not has_mgmt_coord:
        common_penalty += 12.0
        reasons.append("инфобез/DLP/SIEM без упр.контура (-12)")

    if _HSE_SEC_RE.search(full_text) and not has_mgmt_coord:
        common_penalty += 12.0
        reasons.append("СОТ/ПБ/экология/допуски без упр.контура (-12)")

    if _LAW_ENFORCEMENT_RE.search(full_text):
        le_pen = float(scoring_cfg.get("law_enforcement_penalty", 8.0))
        common_penalty += le_pen
        reasons.append(f"требование опыта в МВД/ФСБ/органах (-{le_pen:g})")

    if _SANCTIONS_COMPLIANCE_RE.search(full_text):
        reasons.append("профессиональное требование: санкционный комплаенс / OFAC")
    if _LANGUAGE_RISK_RE.search(full_text):
        language_penalty = 2.0
        common_penalty += language_penalty
        reasons.append(f"языковой риск: требуется высокий уровень английского (-{language_penalty:g})")

    if _CALL_CENTER_RE.search(full_text):
        common_penalty += 14.0
        reasons.append("колл-центр/входящие продажи/поддержка (-14)")

    barrier_hits = 0
    barrier_pen = float(scoring_cfg.get("barrier_penalty", 14.0))
    for b_pat in getattr(config, "barrier_patterns", []):
        # Config v0.1 stores structured barrier records; legacy scoring reads
        # only their regex for backward-compatible diagnostics.
        b_pattern = b_pat.get("pattern", "") if isinstance(b_pat, dict) else b_pat
        if b_pattern and _compile_pattern(str(b_pattern)).search(full_text):
            barrier_hits += 1
    if barrier_hits:
        total_barrier_pen = min(35.0, round(barrier_hits * barrier_pen, 1))
        common_penalty += total_barrier_pen
        reasons.append(f"[барьер] стоп-требования x{barrier_hits} (-{total_barrier_pen:g})")

    if _BANK_FX_COMPLIANCE_RE.search(full_text):
        fx_pen = float(scoring_cfg.get("bank_fx_compliance_penalty", 14.0))
        common_penalty += fx_pen
        reasons.append(f"узкий банковско-ВЭД/валютный комплаенс (-{fx_pen:g})")

    if _SPORT_RETAIL_RE.search(full_text):
        sr_pen = float(scoring_cfg.get("sport_retail_penalty", 16.0))
        common_penalty += sr_pen
        reasons.append(f"розничный спорт-ритейл (-{sr_pen:g})")

    if _RESTAURANT_NON_SPORT_RE.search(full_text) and not re.search(r"\b(спорт\w*|спортивн\w*|фитнес\w*|федерац\w*)\b", full_text):
        common_penalty += 12.0
        reasons.append("нецелевой общепит/ресторанный блок (-12)")

    if re.search(r"\b(управляющ\w*\s+(?:жк|жил\w*\s+комплекс\w*)|эксплуатац\w*\s+жил\w*\s+недвижимост\w*)\b", full_text):
        common_penalty += 14.0
        reasons.append("профиль жилой недвижимости / ЖК вне целевых направлений (-14)")

    for pat, pen in config.global_title_penalties:
        if _compile_pattern(str(pat)).search(title):
            soft_pen = min(12.0, round(abs(float(pen)) * 0.65, 1))
            common_penalty += soft_pen
            reasons.append(f"маркер [заг]: {pat} (-{soft_pen:g})")

    for pat, pen in config.global_body_penalties:
        if _compile_pattern(str(pat)).search(desc):
            soft_pen = min(10.0, round(abs(float(pen)) * 0.55, 1))
            common_penalty += soft_pen
            reasons.append(f"маркер [опис]: {pat} (-{soft_pen:g})")

    if stopwords:
        for sw in stopwords:
            sw_clean = _strip_html(sw)
            if sw_clean and sw_clean in full_text:
                common_penalty += 6.0
                reasons.append(f"стоп-слово: {sw_clean} (-6)")

    mgmt_hits = len(_MGMT_COORD_RE.findall(full_text))
    mgmt_cap = float(scoring_cfg.get("mgmt_coord_bonus_cap", 14.0))
    if mgmt_hits:
        mgmt_bonus = min(mgmt_cap, round(mgmt_hits * 1.5, 1))
        common_bonus += mgmt_bonus
        reasons.append(f"управление/координация (+{mgmt_bonus:g})")

    green_hits = len(_GREEN_ZONE_RE.findall(full_text))
    if green_hits:
        green_bonus = min(8.0, round(green_hits * 1.2, 1))
        common_bonus += green_bonus
        reasons.append(f"рычаги/процессы (+{green_bonus:g})")

    has_strong_process = bool(re.search(r"\b(регламент\w*|бизнес-процесс\w*|координац\w*|kpi|кпэ|smart)\b", full_text))
    if _JUNIOR_SALES_RE.search(full_text) and not has_strong_process:
        sales_pen = float(scoring_cfg.get("junior_sales_penalty", 12.0))
        common_penalty += sales_pen
        reasons.append(f"продажно-сбытовой уклон без процессного контура (-{sales_pen:g})")
    if _EXP_1_3_RE.search(full_text) and _JUNIOR_SALES_RE.search(full_text) and not has_strong_process:
        common_penalty += 6.0
        reasons.append("грейд 1–3 + продажи (-6)")

    if _VAGUE_NO_LEVERS_RE.search(desc) and not _GREEN_ZONE_RE.search(title):
        common_penalty += 5.0
        reasons.append("размытая зона/рутина (-5)")

    skills_bonus_max = float(scoring_cfg.get("skills_bonus_max", 6.0))

    best_id = 1
    best_name = "Профиль 1"
    best_score = 0.0
    best_reasons: list[str] = []
    best_skill_summary = ""
    best_skill_pct = 0
    best_matched_skills: list[str] = []
    best_missing_skills: list[str] = []
    profile_scores: dict[str, float] = {}

    for profile in config.profiles:
        pid = int(profile.get("id", 1))
        p_code = str(profile.get("code", f"P{pid}"))
        p_name = str(profile.get("name") or profile.get("title") or f"Профиль {pid}")
        p_weight = float(profile.get("weight", 1.0))

        raw_pos = 0.0
        raw_neg = 0.0
        matched_tags: list[str] = []

        for kw, w in profile.get("title_boost", []):
            if _compile_pattern(str(kw)).search(title):
                add_val = min(22.0, round(float(w) * 2.2, 1))
                raw_pos += add_val
                matched_tags.append(f"+{kw} [заг +{add_val:g}]")

        for kw, w in profile.get("body_boost", []):
            if _compile_pattern(str(kw)).search(desc):
                add_val = min(14.0, round(float(w) * 1.8, 1))
                raw_pos += add_val
                matched_tags.append(f"+{kw} [опис +{add_val:g}]")

        for kw, w in profile.get("negative", []):
            if _compile_pattern(str(kw)).search(full_text):
                neg_val = min(10.0, round(abs(float(w)) * 0.8, 1))
                raw_neg += neg_val
                matched_tags.append(f"-{kw} (-{neg_val:g})")

        skill_info = analyze_profile_skills(dict(profile), full_text)
        skill_bonus = round((skill_info["match_pct"] / 100.0) * skills_bonus_max, 1)
        if skill_bonus > 0:
            matched_tags.append(f"совпадение навыков +{skill_bonus:g}")

        capped_pos = min(65.0, raw_pos * p_weight)
        total_p = _clamp_0_100(capped_pos + skill_bonus + common_bonus - common_penalty - raw_neg)
        domain_anchor = _PROFILE_DOMAIN_ANCHORS.get(p_code)
        sports_anchor_missing = (
            p_code in ("P1", "P2")
            and not _SPORT_DOMAIN_ANCHOR_RE.search(sports_context_text(title_raw, desc_raw))
        )
        if domain_anchor is not None and (
            not domain_anchor.search(full_text) or sports_anchor_missing
        ):
            total_p = min(total_p, 40.0)
            matched_tags.append("нет профильного отраслевого/функционального якоря: рейтинг ограничен 48")


        profile_scores[p_code] = total_p
        profile_scores[str(pid)] = total_p

        if total_p > best_score:
            best_score = total_p
            best_id = pid
            best_name = p_name
            best_reasons = matched_tags[:8]
            best_skill_summary = skill_info["summary"]
            best_skill_pct = skill_info["match_pct"]
            best_matched_skills = skill_info["matched_skills"]
            best_missing_skills = skill_info["missing_skills"]

    high_th = float(scoring_cfg.get("priority_high", 72))
    med_th = float(scoring_cfg.get("priority_medium", 52))
    if best_score >= high_th:
        priority = "high"
    elif best_score >= med_th:
        priority = "medium"
    else:
        priority = "low"

    duties_snippet, reqs_snippet = _extract_snippets(desc_raw)

    reason_parts = [
        f"рейтинг: {best_score:g}/100 ({best_name})",
        *reasons,
    ]
    if best_skill_summary:
        reason_parts.append(best_skill_summary)
    reason_parts.extend(best_reasons)
    full_reasons_str = "; ".join(reason_parts)

    return {
        "scoring_version": config.scoring_version,
        "best_profile_id": best_id,
        "best_profile_name": best_name,
        "recommended_resume": best_name,
        "recommended_resume_title": best_name,
        "best_score": best_score,
        "score": best_score,
        "total_score": best_score,
        "priority": priority,
        "reasons": full_reasons_str,
        "matched_keywords": full_reasons_str,
        "profile_scores": profile_scores,
        "city": city_label,
        "zone": zone_label,
        "work_format": work_format,
        "experience_norm": exp_norm,
        "is_decree": is_decree,
        "has_description": has_description,
        "duties_snippet": duties_snippet,
        "reqs_snippet": reqs_snippet,
        "skill_match_pct": best_skill_pct,
        "skill_match_summary": best_skill_summary,
        "matched_skills": best_matched_skills,
        "missing_skills": best_missing_skills,
    }


class VacancyScorer:
    def __init__(self, config: Settings, stopwords: set[str] | None = None) -> None:
        self.config = config
        self.stopwords = stopwords or set()

    def score(self, vacancy: dict[str, Any]) -> dict[str, Any]:
        return score_vacancy(vacancy, self.config, self.stopwords)

    def score_vacancy(self, vacancy: dict[str, Any]) -> dict[str, Any]:
        return score_vacancy(vacancy, self.config, self.stopwords)

# Vacancy Hunter v0.1: evidence-based multidimensional scoring.
# Legacy heuristics remain diagnostics only; they do not establish experience.
import json
from functools import lru_cache
from pathlib import Path
from application_assistant.selector import select_candidate_profile, sports_context_text


@lru_cache(maxsize=4)
def _load_fact_registry(path: str) -> dict[str, Any]:
    registry_path = Path(path)
    if not registry_path.is_absolute():
        registry_path = Path(__file__).resolve().parent / registry_path
    if not registry_path.exists():
        registry_path = Path(__file__).resolve().parent / "data" / "candidate_facts.json"
    try:
        data = json.loads(registry_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"facts": []}
    except (OSError, json.JSONDecodeError):
        return {"facts": []}


def _dimension_score(value: float) -> float:
    return _clamp_0_100(value)


def _candidate_evidence_scores(
    selection: dict[str, Any],
    has_sport_context: bool = False,
) -> dict[str, float]:
    scores = {f"P{i}": 0.0 for i in range(1, 6)}
    # A multi-profile fact contributes only to profiles the selector retained
    # as relevant for this vacancy; otherwise generic operational facts can
    # inflate unrelated secondary profiles (notably P3).
    selected_profiles = {
        str(selection.get("primary_profile") or ""),
        *(str(profile) for profile in selection.get("secondary_profiles", [])),
    }
    # P3 evidence must match security-specific vacancy topics. General coordination,
    # subsidiary management, inventory, contract handling, and documentation are
    # transferable skills, not proof of counterparty screening or security work.
    p3_evidence_topics = {
        "counterparty_checks", "due_diligence", "security_coordination",
    }
    vacancy_topics = set(selection.get("vacancy_topics") or [])
    has_explicit_p3_context = bool(vacancy_topics.intersection(p3_evidence_topics))
    for fact in selection.get("selected_facts", []):
        # Broad "event" matching must not turn corporate events into sports experience.
        if str(fact.get("id") or "").startswith("SPORT_") and not has_sport_context:
            continue
        if fact.get("confidence") not in ("confirmed", "careful"):
            continue
        weight = float(fact.get("relevance_score") or 0)
        if fact.get("confidence") == "careful":
            weight *= 0.65
        matched_topics = set(fact.get("matched_topics") or [])
        for profile in fact.get("profiles", []):
            if profile not in scores or profile not in selected_profiles:
                continue
            if profile == "P3":
                has_direct_security_match = bool(matched_topics.intersection(p3_evidence_topics))
                # Field-inspection experience is supporting P3 evidence only when
                # the vacancy independently contains an explicit security anchor.
                has_contextual_inspection_match = (
                    has_explicit_p3_context and "inspections" in matched_topics
                )
                if not (has_direct_security_match or has_contextual_inspection_match):
                    continue
            scores[profile] += weight
    result = {code: _dimension_score(points * 2.2) for code, points in scores.items()}
    result.update({str(index): result[f"P{index}"] for index in range(1, 6)})
    return result


def _industry_affinity(
    text: str,
    profile: str,
    has_sport_context: bool | None = None,
) -> tuple[float, str]:
    if has_sport_context is None:
        has_sport_context = bool(
            _SPORT_DOMAIN_ANCHOR_RE.search(sports_context_text("", text))
        )
    if profile in ("P1", "P2") and has_sport_context:
        return 100.0, "подтверждён спортивный отраслевой контекст"
    if profile == "P3" and _DUE_DILIGENCE_RISK_RE.search(text):
        return 90.0, "проверки контрагентов и оценка рисков"
    if profile == "P4" and re.search(r"\b(партн[её]р|спонсор|b2b|корпоративн\w*\s+клиент)\w*", text, re.I):
        return 85.0, "корпоративные клиенты и партнёрства"
    if profile == "P5" and _MGMT_COORD_RE.search(text):
        return 75.0, "операционная координация и проекты"
    if not text.strip():
        return 50.0, "отраслевой контекст неизвестен"
    return 35.0, "целевой отраслевой якорь не обнаружен"


def _critical_requirements(text, patterns, registry, has_description):
    facts = list(registry.get("facts") or [])
    fact_text = " ".join(
        str(f.get("category") or "") + " " + str(f.get("fact") or "") + " "
        + " ".join(str(tag) for tag in (f.get("relevance_tags") or []))
        for f in facts if f.get("confidence") in ("confirmed", "careful")
    ).lower()
    statuses, warnings = [], []
    if not has_description:
        return 50.0, [{"code": "description", "status": "unknown"}], [
            "Описание вакансии не загружено: критические требования неизвестны."
        ]
    for item in patterns:
        pattern = str(item.get("pattern") or "")
        if not pattern or not re.search(pattern, text, re.I):
            continue
        evidence_tags = [str(x) for x in item.get("evidence_tags", [])]
        found = any(tag.lower() in fact_text for tag in evidence_tags)
        status = "confirmed" if found else "unknown"
        statuses.append({"code": str(item.get("code") or "critical_requirement"), "status": status})
        if status == "unknown":
            warnings.append(
                f"Критическое требование «{item.get('label') or item.get('code')}»: "
                "в реестре нет прямого подтверждения; нужна ручная проверка."
            )
    if not statuses:
        return 100.0, [], []
    confirmed = sum(1 for item in statuses if item["status"] == "confirmed")
    return _dimension_score(50.0 + 50.0 * confirmed / len(statuses)), statuses, warnings


def _finance_dimension(estimated_net, zone_code, config):
    if estimated_net is None:
        return 50.0, "зарплата неизвестна; профессиональная оценка не затрагивается"
    threshold_key = {
        "moscow_mo": "min_salary_moscow_mo",
        "regions_rf": "min_salary_regions_rf",
        "abroad_cis": "min_salary_cis",
    }.get(zone_code, "min_salary_regions_rf")
    threshold = float(config.search.get(threshold_key, 200000))
    if threshold <= 0:
        return 50.0, "финансовый ориентир не настроен"
    return _dimension_score(estimated_net / threshold * 100), (
        f"гарантированная нижняя оценка {int(estimated_net)} ₽ net при ориентире {int(threshold)} ₽"
    )


def _commercial_mismatch_warnings(full_text: str) -> list[str]:
    text = str(full_text or "")
    warnings = []
    cold_search = re.search(
        r"холодн\w*\s+(?:звонк\w*|контакт\w*|продаж\w*)|"
        r"самостоятельн\w*.{0,70}(?:поиск\w*|привлечен\w*|наход\w*|привлек\w*|искать).{0,50}(?:клиент\w*|спонсор\w*|партнер\w*|партнёр\w*)|"
        r"(?:поиск\w*|привлечен\w*|наход\w*|привлек\w*|искать).{0,50}(?:клиент\w*|спонсор\w*|партнер\w*|партнёр\w*).{0,40}(?:с\s+нуля|самостоятельн\w*)|"
        r"лидогенерац\w*",
        text, re.I | re.S,
    )
    cold_negation = re.search(
        r"(?:без|не требуется|не предполагает|не предусматривает).{0,35}"
        r"(?:холодн\w*|поиск\w*\s+(?:нов\w*\s+)?клиент\w*)",
        text, re.I | re.S,
    )
    if cold_search and not cold_negation:
        warnings.append(
            "Условия могут требовать самостоятельного холодного привлечения клиентов, спонсоров или партнёров; проверить до отклика."
        )

    commission_only = re.search(
        r"(?:только\s+процент\w*|без\s+(?:фиксированн\w*\s+)?оклад\w*|"
        r"оплат\w*.{0,35}процент\w*.{0,35}(?:сдел\w*|продаж\w*|выручк\w*)|"
        r"процент\w*.{0,35}(?:от\s+)?(?:оплаченн\w*\s+)?сдел\w*)",
        text, re.I | re.S,
    )
    fixed_pay_mentioned = re.search(
        r"(?:оклад|фиксированн\w*\s+(?:част\w*|оплат\w*|зарплат\w*)|гарантированн\w*\s+(?:доход\w*|оплат\w*))",
        text, re.I,
    )
    if commission_only and not fixed_pay_mentioned:
        warnings.append(
            "Оплата может быть преимущественно комиссионной или зависеть от сделок; гарантированный фикс не подтверждён."
        )
    return warnings


def _organization_dimension(work_format, employment, full_text):
    score, notes = 75.0, []
    if work_format:
        notes.append(f"формат указан: {work_format}")
    else:
        notes.append("формат работы не указан")
        score -= 5.0
    if employment:
        notes.append(f"тип занятости: {employment}")
    else:
        notes.append("тип занятости не указан")
        score -= 5.0
    commercial_warnings = _commercial_mismatch_warnings(full_text)
    if any("холодного привлечения" in warning for warning in commercial_warnings):
        score -= 25.0
        notes.append("вероятно требуется самостоятельное холодное привлечение — существенное несоответствие")
    if any("комиссионной" in warning for warning in commercial_warnings):
        score -= 25.0
        notes.append("гарантированный фикс не подтверждён, возможна комиссионная модель")
    if re.search(r"ненормированн\w*\s+рабоч\w*\s+день|постоянн\w*\s+переработк", full_text, re.I):
        score -= 10.0
        notes.append("возможен риск постоянных переработок")
    return _dimension_score(score), notes

def score_vacancy(vacancy: dict[str, Any], config: Settings, stopwords: set[str] | None = None) -> dict[str, Any]:
    legacy = _legacy_score_vacancy(vacancy, config, stopwords)
    title = _strip_html(str(vacancy.get("title") or ""))
    description = _strip_html(_get_description_raw(vacancy))
    city = _extract_city_strict(vacancy)
    full_text = f"{title} {city} {description}".strip()
    has_description = bool(description)
    zone_code = _detect_zone_code(city, str(vacancy.get("salary_currency") or ""))
    estimated_net, _, _ = _estimate_net_salary_rub(vacancy, _zone_label(zone_code))

    registry_path = str(config.paths.get("candidate_facts_path", "data/candidate_facts.json"))
    registry = _load_fact_registry(registry_path)
    selection = select_candidate_profile(
        {"vacancy_id": str(vacancy.get("vacancy_id") or vacancy.get("id") or ""),
         "title": title, "description": description},
        registry, max_facts=100,
    )
    has_sport_context = bool(selection.get("has_sport_context", False))
    evidence_scores = _candidate_evidence_scores(selection, has_sport_context=has_sport_context)
    residential_non_target = bool(re.search(
        r"\b(управляющ\w*\s+(?:жил\w*\s+комплекс\w*|жк)|эксплуатац\w*\s+жил\w*\s+недвижимост\w*)\b",
        full_text, re.I,
    ))
    if residential_non_target:
        evidence_scores["P5"] = min(evidence_scores["P5"], 48.0)
    # The selector identifies the vacancy's primary job function. If the
    # candidate has any relevant verified evidence for that profile, keep it
    # as the recommended resume instead of letting generic cross-profile
    # facts (for example, coordination or contracts) pull the choice elsewhere.
    # If the primary profile has no evidence, fall back to the strongest
    # evidence-backed profile; ties still prefer the selector's primary profile.
    primary_profile = str(selection.get("primary_profile") or "")
    if primary_profile in evidence_scores and evidence_scores[primary_profile] > 0:
        best_profile = primary_profile
    else:
        best_profile = max(
            (f"P{i}" for i in range(1, 6)),
            key=lambda code: (
                evidence_scores[code],
                code == primary_profile,
                -int(code[1:]),
            ),
        )
    professional = evidence_scores[best_profile]
    industry, industry_note = _industry_affinity(
        full_text, best_profile, has_sport_context=has_sport_context
    )
    critical, critical_statuses, critical_warnings = _critical_requirements(
        full_text, list(getattr(config, "barrier_patterns", []) or []), registry, has_description
    )
    commercial_warnings = _commercial_mismatch_warnings(full_text)
    critical_warnings.extend(commercial_warnings)
    finance, finance_note = _finance_dimension(estimated_net, zone_code, config)
    organization, organization_notes = _organization_dimension(
        str(vacancy.get("work_format") or legacy.get("work_format") or ""),
        str(vacancy.get("employment") or ""), full_text,
    )
    completeness = _dimension_score(
        (40.0 if has_description else 0.0) + (10.0 if title else 0.0)
        + (10.0 if city != "не указан" else 0.0) + (20.0 if estimated_net is not None else 0.0)
        + (10.0 if vacancy.get("employment") else 0.0)
        + (10.0 if vacancy.get("experience") else 0.0)
    )
    total = _dimension_score(
        professional * 0.55 + industry * 0.15 + critical * 0.10
        + finance * 0.08 + organization * 0.07 + completeness * 0.05
    )
    high_th = float(config.scoring.get("priority_high", 72))
    med_th = float(config.scoring.get("priority_medium", 52))

    # An unconfirmed mandatory specialist requirement blocks the top priority.
    # Keep all six dimension scores intact, but cap the composite score so a
    # strong general match cannot hide a critical qualification gap.
    unknown_critical = [
        item for item in critical_statuses
        if item.get("status") == "unknown" and item.get("code") != "description"
    ]
    priority_gate_applied = bool(unknown_critical and total >= high_th)
    uncapped_total = total
    if priority_gate_applied:
        total = min(total, max(0.0, high_th - 0.1))
        labels = ", ".join(str(item.get("code") or "требование") for item in unknown_critical)
        critical_warnings.append(
            "Высокий приоритет ограничен: не подтверждены обязательные критические требования "
            f"({labels}); требуется ручная проверка."
        )

    priority = "high" if total >= high_th else "medium" if total >= med_th else "low"
    profile_id = int(best_profile[1:])
    profile_name = next(
        (str(p.get("name") or p.get("title") or best_profile)
         for p in config.profiles if str(p.get("code")) == best_profile), best_profile
    )
    evidence_ids = [
        str(fact.get("id") or "") for fact in selection.get("selected_facts", [])
        if best_profile in (fact.get("profiles") or [])
    ]
    dimensions = {
        "professional_fit": professional, "industry_affinity": industry,
        "critical_requirements": critical, "finance": finance,
        "organizational_conditions": organization, "information_completeness": completeness,
    }
    reasons = [
        f"профессиональное соответствие подтверждённым фактам: {professional:g}/100",
        f"отраслевая близость: {industry:g}/100 ({industry_note})",
        f"критические требования: {critical:g}/100",
        f"финансы: {finance:g}/100 ({finance_note})",
        f"организационные условия: {organization:g}/100 ({'; '.join(organization_notes)})",
        f"полнота информации: {completeness:g}/100",
        f"подтверждающие факты реестра: {', '.join(evidence_ids) if evidence_ids else 'нет прямых совпадений'}",
        *critical_warnings, str(legacy.get("reasons") or ""),
    ]
    reason_text = "; ".join(reasons)
    return {
        **legacy, "scoring_version": config.scoring_version,
        "best_profile_id": profile_id, "best_profile_name": profile_name,
        "recommended_resume": profile_name, "recommended_resume_title": profile_name,
        "best_score": professional, "score": total, "total_score": total, "priority": priority,
        "profile_scores": evidence_scores, "legacy_profile_scores": legacy.get("profile_scores", {}),
        "legacy_best_score": legacy.get("best_score", 0.0),
        "dimension_scores": dimensions, "critical_requirements": critical_statuses,
        "critical_warnings": critical_warnings, "priority_gate_applied": priority_gate_applied,
        "uncapped_total_score": uncapped_total, "candidate_evidence_ids": evidence_ids,
        "selected_candidate_facts": selection.get("selected_facts", []),
        "industry_affinity_reason": industry_note, "reasons": reason_text, "matched_keywords": reason_text,
    }

