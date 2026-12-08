from __future__ import annotations

import re
from collections import Counter
from html import unescape
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from config import SCORING_VERSION, Settings
from scoring import (
    _detect_format,
    _detect_zone_code,
    _extract_city_strict,
    _extract_snippets,
    _normalize_experience,
    _zone_label,
)


HANDLED_STATUSES = {"applied", "rejected", "skip", "hold"}
VALID_STATUSES = {"new", "applied", "rejected", "skip", "hold"}

_TAG_RE = re.compile(r"<[^>]+>")
_MULTI_SPACE_RE = re.compile(r"[ \t]+")


def _clean_url(raw_url: Any, vacancy_id: Any) -> str:
    u = str(raw_url or "").strip()
    if u:
        return u.split("?", 1)[0]
    vid_s = str(vacancy_id or "").strip()
    if vid_s:
        return f"https://hh.ru/vacancy/{vid_s}"
    return ""


def _clean_area(raw_area: str) -> str:
    if not raw_area:
        return ""
    return re.sub(r"\s+", " ", str(raw_area)).strip()


def _strip_text(raw: Any) -> str:
    if raw is None:
        return ""
    unescaped = unescape(_TAG_RE.sub(" ", str(raw)))
    lines = [_MULTI_SPACE_RE.sub(" ", ln).strip() for ln in unescaped.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def _normalize_status(raw_status: Any) -> str:
    st = str(raw_status or "new").strip().lower()
    return st if st in VALID_STATUSES else "new"


def _score_val(v: dict[str, Any]) -> float:
    for key in ("total_score", "best_score", "score"):
        val = v.get(key)
        if isinstance(val, (int, float)):
            return float(val)
        if isinstance(val, str) and val.strip():
            try:
                return float(val.strip().replace(",", "."))
            except ValueError:
                pass
    return 0.0


def _cfg_float(obj: Any, key: str, default: float) -> float:
    try:
        val = obj[key] if isinstance(obj, dict) else getattr(obj, key, default)
        return float(val)
    except Exception:
        return default


def _cfg_str(obj: Any, key: str, default: str) -> str:
    try:
        val = obj[key] if isinstance(obj, dict) else getattr(obj, key, default)
        return str(val) if val else default
    except Exception:
        return default


def _enrich_display_fields(v: dict[str, Any]) -> dict[str, Any]:
    city = str(v.get("city") or "").strip()
    if not city:
        city = _extract_city_strict(v)

    zone = str(v.get("zone") or "").strip()
    if not zone:
        zone_code = _detect_zone_code(city, str(v.get("salary_currency") or ""))
        zone = _zone_label(zone_code)

    desc_raw = str(v.get("raw_text") or v.get("description") or "")
    full_text = f"{v.get('title') or ''} {city.lower()} {_strip_text(desc_raw).lower()}"

    work_format = str(v.get("work_format") or "").strip()
    if not work_format:
        work_format = _detect_format(str(v.get("schedule") or ""), str(v.get("employment") or ""), full_text) or "не указан"

    exp_norm = str(v.get("experience_norm") or "").strip()
    if not exp_norm:
        exp_norm = _normalize_experience(str(v.get("experience") or ""), full_text) or "не указан"

    duties = str(v.get("duties_snippet") or "").strip()
    reqs = str(v.get("reqs_snippet") or "").strip()
    if (not duties or not reqs) and desc_raw.strip():
        d_auto, r_auto = _extract_snippets(desc_raw)
        duties = duties or d_auto
        reqs = reqs or r_auto

    skill_summary = str(v.get("skill_match_summary") or "").strip()
    if not skill_summary:
        reasons_txt = str(v.get("reasons") or v.get("matched_keywords") or "")
        m = re.search(r"(Навыки\s+[^;]+)", reasons_txt)
        if m:
            skill_summary = m.group(1).strip()

    return {
        **v,
        "city": city,
        "zone": zone,
        "work_format": work_format,
        "experience_norm": exp_norm,
        "duties_snippet": duties,
        "reqs_snippet": reqs,
        "skill_match_summary": skill_summary,
    }


class ReportGenerator:
    def __init__(self, settings: Settings):
        self.settings = settings

    @staticmethod
    def _build_row(v: dict[str, Any]) -> list[Any]:
        item = _enrich_display_fields(v)
        vid = _strip_text(item.get("vacancy_id") or "")
        return [
            round(_score_val(item), 2),
            _strip_text(item.get("priority") or "low"),
            _normalize_status(item.get("status")),
            _strip_text(item.get("title") or ""),
            _strip_text(item.get("company") or ""),
            _strip_text(item.get("salary") or "[з/п не указана]"),
            _clean_area(_strip_text(item.get("city") or item.get("area") or "")),
            _strip_text(item.get("zone") or ""),
            _strip_text(item.get("work_format") or ""),
            _strip_text(item.get("experience_norm") or ""),
            _strip_text(item.get("recommended_resume") or item.get("best_profile_name") or ""),
            _strip_text(item.get("skill_match_summary") or ""),
            _strip_text(item.get("duties_snippet") or ""),
            _strip_text(item.get("reqs_snippet") or ""),
            _strip_text(item.get("reasons") or item.get("matched_keywords") or ""),
            _clean_url(item.get("url") or "", vid),
            vid,
        ]

    @staticmethod
    def _style_sheet(ws: Any, headers: list[str]) -> None:
        header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True)
        link_font = Font(color="0563C1", underline="single")
        ws.freeze_panes = "A2"

        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(vertical="center", wrap_text=True)

        col_widths = {
            1: 10,
            2: 12,
            3: 12,
            4: 34,
            5: 24,
            6: 22,
            7: 18,
            8: 16,
            9: 14,
            10: 14,
            11: 30,
            12: 44,
            13: 44,
            14: 44,
            15: 56,
            16: 36,
            17: 13,
        }
        for col_idx, width in col_widths.items():
            col_letter = ws.cell(row=1, column=col_idx).column_letter
            ws.column_dimensions[col_letter].width = width

        link_col_idx = headers.index("Ссылка") + 1 if "Ссылка" in headers else None

        for row_idx in range(2, ws.max_row + 1):
            for col_idx in range(1, len(headers) + 1):
                c = ws.cell(row=row_idx, column=col_idx)
                c.alignment = Alignment(vertical="top", wrap_text=(col_idx in (4, 5, 7, 11, 12, 13, 14, 15)))
            if link_col_idx:
                lc = ws.cell(row=row_idx, column=link_col_idx)
                raw_link = str(lc.value or "").strip()
                if raw_link.startswith(("http://", "https://")):
                    lc.hyperlink = raw_link
                    lc.font = link_font

    def export_excel(self, vacancies: list[dict[str, Any]], output_path: str | Path | None = None) -> Path:
        excel_default = _cfg_str(self.settings.paths, "excel_path", "output/vacancies_mvp.xlsx")
        target = Path(output_path or excel_default)
        target.parent.mkdir(parents=True, exist_ok=True)

        min_export = _cfg_float(self.settings.scoring, "min_score_to_export", 62.0)

        headers = [
            "Баллы",
            "Приоритет",
            "Статус",
            "Вакансия",
            "Компания",
            "Зарплата",
            "Город",
            "Зона",
            "Формат",
            "Опыт",
            "Рекомендуемое резюме",
            "Совпадение навыков",
            "Обязанности (выдержка)",
            "Требования (выдержка)",
            "Причины / маркеры",
            "Ссылка",
            "ID",
        ]

        wb = Workbook()
        ws = wb.active
        ws.title = "Top Vacancies"
        ws.append(headers)

        active_passed = [
            v
            for v in vacancies
            if _normalize_status(v.get("status")) not in HANDLED_STATUSES and _score_val(v) >= min_export
        ]
        active_passed.sort(key=_score_val, reverse=True)

        for v in active_passed:
            ws.append(self._build_row(v))
        self._style_sheet(ws, headers)

        ws_handled = wb.create_sheet(title="Handled")
        ws_handled.append(headers)

        handled = [v for v in vacancies if _normalize_status(v.get("status")) in HANDLED_STATUSES]
        handled.sort(key=_score_val, reverse=True)

        for v in handled:
            ws_handled.append(self._build_row(v))
        self._style_sheet(ws_handled, headers)

        wb.save(target)
        return target

    def export_markdown(self, vacancies: list[dict[str, Any]], output_path: str | Path | None = None) -> Path:
        report_default = _cfg_str(self.settings.paths, "report_path", "output/report_mvp.md")
        target = Path(output_path or report_default)
        target.parent.mkdir(parents=True, exist_ok=True)

        min_export = _cfg_float(self.settings.scoring, "min_score_to_export", 62.0)
        version = str(self.settings.scoring_version or SCORING_VERSION)

        enriched_all = [_enrich_display_fields(v) for v in vacancies]
        active_new = [v for v in enriched_all if _normalize_status(v.get("status")) not in HANDLED_STATUSES]
        handled = [v for v in enriched_all if _normalize_status(v.get("status")) in HANDLED_STATUSES]

        passed_new = [v for v in active_new if _score_val(v) >= min_export]
        passed_new.sort(key=_score_val, reverse=True)

        below_new = [v for v in active_new if _score_val(v) < min_export]
        below_new.sort(key=_score_val)

        profile_counts: Counter[str] = Counter()
        for v in passed_new:
            pname = str(v.get("recommended_resume") or v.get("best_profile_name") or "Без профиля")
            profile_counts[pname] += 1

        prio_counts = Counter(str(v.get("priority") or "low").lower() for v in active_new)
        status_counts = Counter(_normalize_status(v.get("status")) for v in enriched_all)
        with_desc = sum(1 for v in enriched_all if str(v.get("raw_text") or "").strip())

        lines: list[str] = [
            "# Отчёт по поиску вакансий (Vacancy Hunter MVP)",
            "",
            f"- **Версия правил скоринга:** `{version}`",
            f"- **Порог выгрузки в Excel (`min_score_to_export`):** `{min_export:g}`",
            f"- **Всего вакансий в базе:** `{len(enriched_all)}` (новых к разбору: `{len(active_new)}`, разобрано/отработано: `{len(handled)}`)",
            f"- **С загруженным описанием:** `{with_desc}`",
            f"- **Новых вакансий прошли порог выгрузки:** `{len(passed_new)}`",
            f"- **Новых вакансий ниже порога:** `{len(below_new)}`",
            "",
            "## Распределение новых вакансий по 5 резюме (прошедших порог)",
            "",
        ]

        if self.settings.profiles:
            for p in self.settings.profiles:
                pname = str(p.get("name") or p.get("title") or f"Профиль {p.get('id')}")
                lines.append(f"- **{pname}:** {profile_counts.get(pname, 0)}")
        else:
            for pname, cnt in profile_counts.most_common():
                lines.append(f"- **{pname}:** {cnt}")

        lines.extend(
            [
                "",
                "## Распределение по приоритетам (новые к разбору)",
                "",
                f"- **high:** {prio_counts.get('high', 0)}",
                f"- **medium:** {prio_counts.get('medium', 0)}",
                f"- **low:** {prio_counts.get('low', 0)}",
                "",
                "## Распределение по статусам (вся база)",
                "",
                f"- **new:** {status_counts.get('new', 0)}",
                f"- **applied:** {status_counts.get('applied', 0)}",
                f"- **rejected:** {status_counts.get('rejected', 0)}",
                f"- **skip:** {status_counts.get('skip', 0)}",
                f"- **hold:** {status_counts.get('hold', 0)}",
                "",
                "## Топ новых вакансий для рассмотрения",
                "",
            ]
        )

        if not passed_new:
            lines.append("_Новых вакансий с баллом выше порога пока нет._")
            lines.append("")
        else:
            for v in passed_new[:30]:
                vid = _strip_text(v.get("vacancy_id") or "")
                sc = _score_val(v)
                title = _strip_text(v.get("title") or "Без названия")
                company = _strip_text(v.get("company") or "Компания не указана")
                salary = _strip_text(v.get("salary") or "[з/п не указана]")
                city = _clean_area(_strip_text(v.get("city") or v.get("area") or ""))
                zone = _strip_text(v.get("zone") or "")
                fmt = _strip_text(v.get("work_format") or "")
                exp = _strip_text(v.get("experience_norm") or "")
                meta_str = " · ".join(x for x in [city, zone, fmt, f"опыт {exp}" if exp else ""] if x)
                resume = _strip_text(v.get("recommended_resume") or v.get("best_profile_name") or "")
                skill_sum = _strip_text(v.get("skill_match_summary") or "")
                duties = _strip_text(v.get("duties_snippet") or "")
                reqs = _strip_text(v.get("reqs_snippet") or "")
                reasons = _strip_text(v.get("reasons") or v.get("matched_keywords") or "")
                url = _clean_url(v.get("url") or "", vid)
                lines.append(
                    f"- **[{sc:g} б.] {title}** — *{company}* ({salary}"
                    + (f" · {meta_str}" if meta_str else "")
                    + f") | Резюме: `{resume}` | [hh.ru #{vid}]({url})"
                )
                if skill_sum:
                    lines.append(f"  - Совпадение навыков: {skill_sum}")
                if duties:
                    lines.append(f"  - Обязанности: {duties}")
                if reqs:
                    lines.append(f"  - Требования: {reqs}")
                if reasons:
                    lines.append(f"  - Причины: {reasons}")
            lines.append("")

        if handled:
            handled.sort(key=_score_val, reverse=True)
            lines.extend(
                [
                    "## Разобранные / отработанные позиции (скрыты из основного топа)",
                    "",
                ]
            )
            for v in handled[:20]:
                vid = _strip_text(v.get("vacancy_id") or "")
                sc = _score_val(v)
                st = _normalize_status(v.get("status"))
                title = _strip_text(v.get("title") or "Без названия")
                company = _strip_text(v.get("company") or "Компания не указана")
                url = _clean_url(v.get("url") or "", vid)
                lines.append(f"- `[{st}]` **[{sc:g} б.] {title}** — *{company}* | [hh.ru #{vid}]({url})")
            lines.append("")

        lines.extend(
            [
                "## Примеры вакансий ниже порога (для калибровки правил)",
                "",
            ]
        )
        for v in below_new[:15]:
            vid = _strip_text(v.get("vacancy_id") or "")
            sc = _score_val(v)
            title = _strip_text(v.get("title") or "Без названия")
            reasons = _strip_text(v.get("reasons") or v.get("matched_keywords") or "")
            url = _clean_url(v.get("url") or "", vid)
            lines.append(f"- **[{sc:g} б.] {title}** — [hh.ru #{vid}]({url})")
            if reasons:
                lines.append(f"  - Причины: {reasons}")

        target.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
        return target