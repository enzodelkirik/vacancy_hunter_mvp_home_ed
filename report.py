from __future__ import annotations

import json
import re
from collections import Counter
from html import unescape
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from config import SCORING_VERSION, Settings
from application_assistant.planning import build_application_plans, load_candidate_facts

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

    def export_excel(
        self,
        vacancies: list[dict[str, Any]],
        output_path: str | Path | None = None,
        application_drafts: dict[str, dict[str, Any]] | None = None,
        queue_items: list[dict[str, Any]] | None = None,
    ) -> Path:
        excel_default = _cfg_str(self.settings.paths, "excel_path", "output/vacancies_mvp.xlsx")
        target = Path(output_path or excel_default)
        target.parent.mkdir(parents=True, exist_ok=True)
        min_export = _cfg_float(self.settings.scoring, "min_score_to_export", 62.0)
        enriched = [_enrich_display_fields(v) for v in vacancies]
        active = [v for v in enriched if _normalize_status(v.get("status")) not in HANDLED_STATUSES]
        handled = [v for v in enriched if _normalize_status(v.get("status")) in HANDLED_STATUSES]
        active.sort(key=_score_val, reverse=True)
        handled.sort(key=_score_val, reverse=True)
        priority = [v for v in active if _score_val(v) >= min_export]
        profile_codes = [f"P{i}" for i in range(1, 6)]
        headers = [
            "Баллы", "Приоритет", "Статус", "Вакансия", "Компания", "Зарплата (как в объявлении)",
            "Фикс. от", "Фикс. до", "Тип суммы", "Город", "Зона", "Формат", "Опыт",
            "Дата публикации", "Дата обнаружения", "Рекомендуемое резюме",
            "P1: Спорт — проекты", "P2: Спорт — объекты", "P3: Безопасность", "P4: Партнёрства",
            "P5: Операционка", "Совпадение навыков", "Обязанности (выдержка)",
            "Требования (выдержка)", "Причины / маркеры", "Ссылка", "Открыть вакансию", "ID",
            "Проф. соответствие", "Отраслевая близость", "Критические требования",
            "Финансы", "Орг. условия", "Полнота информации",
            "Подтверждающие факты", "Статусы критических требований",
            "Критические предупреждения", "Пояснение оценки",
        ]

        def profile_map(item: dict[str, Any]) -> dict[str, float]:
            raw = item.get("profile_scores") or {}
            if isinstance(raw, str):
                try:
                    raw = json.loads(raw)
                except (TypeError, ValueError):
                    raw = {}
            if not isinstance(raw, dict):
                raw = {}
            result = {}
            for code in profile_codes:
                try:
                    result[code] = float(raw.get(code, raw.get(code[1:], 0)) or 0)
                except (TypeError, ValueError):
                    result[code] = 0.0
            return result

        def as_int(value: Any) -> Any:
            try:
                return int(value) if value is not None and str(value).strip() else None
            except (TypeError, ValueError):
                return None

        def json_value(item: dict[str, Any], key: str, default: Any) -> Any:
            value = item.get(key, default)
            if isinstance(value, str):
                try:
                    value = json.loads(value)
                except (TypeError, ValueError):
                    return default
            return value if isinstance(value, type(default)) else default

        dimension_keys = [
            "professional_fit", "industry_affinity", "critical_requirements",
            "finance", "organizational_conditions", "information_completeness",
        ]

        def dimension_map(item: dict[str, Any]) -> dict[str, float]:
            raw = json_value(item, "dimension_scores", {})
            result = {}
            for key in dimension_keys:
                try:
                    result[key] = round(float(raw.get(key, 0.0) or 0.0), 1)
                except (TypeError, ValueError):
                    result[key] = 0.0
            return result

        def critical_unknown(item: dict[str, Any]) -> bool:
            statuses = json_value(item, "critical_requirements", [])
            warnings = json_value(item, "critical_warnings", [])
            if not str(item.get("raw_text") or "").strip():
                return True
            if warnings:
                return True
            return any(
                str(entry.get("status") or "").lower() in {"unknown", "неизвестно", "not_confirmed"}
                for entry in statuses if isinstance(entry, dict)
            )

        def make_row(item: dict[str, Any]) -> list[Any]:
            vid = _strip_text(item.get("vacancy_id") or "")
            url = _clean_url(item.get("url") or "", vid)
            scores = profile_map(item)
            gross = item.get("salary_gross")
            salary_type = "gross" if gross in (1, True, "1", "true") else (
                "net" if gross in (0, False, "0", "false") else "не указано"
            )
            return [
                round(_score_val(item), 2), _strip_text(item.get("priority") or "low"),
                _normalize_status(item.get("status")), _strip_text(item.get("title") or ""),
                _strip_text(item.get("company") or ""), _strip_text(item.get("salary") or "[з/п не указана]"),
                as_int(item.get("salary_from")), as_int(item.get("salary_to")), salary_type,
                _clean_area(_strip_text(item.get("city") or item.get("area") or "")),
                _strip_text(item.get("zone") or ""), _strip_text(item.get("work_format") or ""),
                _strip_text(item.get("experience_norm") or item.get("experience") or ""),
                _strip_text(item.get("published_at") or ""), _strip_text(item.get("date_found") or ""),
                _strip_text(item.get("recommended_resume") or item.get("recommended_resume_title") or ""),
                scores["P1"], scores["P2"], scores["P3"], scores["P4"], scores["P5"],
                _strip_text(item.get("skill_match_summary") or ""),
                _strip_text(item.get("duties_snippet") or ""), _strip_text(item.get("reqs_snippet") or ""),
                _strip_text(item.get("reasons") or item.get("matched_keywords") or ""),
                url, "Открыть" if url else "", vid,
                *[dimension_map(item)[key] for key in dimension_keys],
                "; ".join(str(x) for x in json_value(item, "candidate_evidence_ids", [])),
                "; ".join(
                    f"{x.get('code', '')}: {x.get('status', '')}"
                    for x in json_value(item, "critical_requirements", []) if isinstance(x, dict)
                ),
                "\n".join(str(x) for x in json_value(item, "critical_warnings", [])),
                _strip_text(item.get("reasons") or item.get("matched_keywords") or ""),
            ]

        wb = Workbook()
        summary = wb.active
        summary.title = "Сводка"
        summary.append(["Показатель", "Значение"])
        summary_data = [
            ("Дата формирования", __import__("datetime").datetime.now().astimezone().strftime("%d.%m.%Y %H:%M:%S")),
            ("Всего вакансий в базе", len(enriched)),
            ("Новых / неразобранных", len(active)),
            (f"В приоритете (балл ≥ {min_export:g})", len(priority)),
            ("Обработанных (отклик / отказ / отложено)", len(handled)),
            ("С загруженным описанием", sum(bool(str(v.get("raw_text") or "").strip()) for v in enriched)),
            ("Без указанной зарплаты", sum(not str(v.get("salary") or "").strip() and v.get("salary_from") is None and v.get("salary_to") is None for v in enriched)),
            ("Без даты публикации", sum(not str(v.get("published_at") or "").strip() for v in enriched)),
            ("Без загруженного описания", sum(not str(v.get("raw_text") or "").strip() for v in enriched)),
        ]
        for row in summary_data:
            summary.append(list(row))
        summary.append([])
        summary.append(["Лучшие вакансии", "Компания", "Баллы", "Рекомендуемое резюме", "Ссылка"])
        for item in priority[:15]:
            vid = _strip_text(item.get("vacancy_id") or "")
            summary.append([
                _strip_text(item.get("title") or ""), _strip_text(item.get("company") or ""),
                round(_score_val(item), 2),
                _strip_text(item.get("recommended_resume") or item.get("recommended_resume_title") or ""),
                _clean_url(item.get("url") or "", vid),
            ])

        def add_data_sheet(name: str, items: list[dict[str, Any]]) -> Any:
            ws = wb.create_sheet(title=name)
            ws.append(headers)
            for item in items:
                ws.append(make_row(item))
            return ws

        high_threshold = _cfg_float(self.settings.scoring, "priority_high", 72.0)
        medium_threshold = _cfg_float(self.settings.scoring, "priority_medium", 52.0)
        needs_review = [v for v in active if critical_unknown(v)]
        review_ids = {str(v.get("vacancy_id") or "") for v in needs_review}
        high_items = [
            v for v in active
            if _score_val(v) >= high_threshold and str(v.get("vacancy_id") or "") not in review_ids
        ]
        look_items = [
            v for v in active
            if medium_threshold <= _score_val(v) < high_threshold
            and str(v.get("vacancy_id") or "") not in review_ids
        ]
        low_items = [
            v for v in active
            if _score_val(v) < medium_threshold and str(v.get("vacancy_id") or "") not in review_ids
        ]

        ws_priority = add_data_sheet("Высокий приоритет", high_items)
        ws_look = add_data_sheet("Стоит посмотреть", look_items)
        ws_review = add_data_sheet("Нужна проверка", needs_review)
        ws_low = add_data_sheet("Низкая вероятность", low_items)
        ws_all = add_data_sheet("Все вакансии", sorted(enriched, key=_score_val, reverse=True))
        ws_profiles = add_data_sheet("По профилям", sorted(enriched, key=_score_val, reverse=True))
        ws_handled = add_data_sheet("Обработанные", handled)

        queue_sheet = wb.create_sheet("Очередь загрузки")
        queue_headers = [
            "Статус очереди", "Предварительный балл", "Вакансия", "Компания", "Город",
            "Зарплата", "ID", "Попыток", "Впервые обнаружена", "Последнее обнаружение",
            "Последняя попытка", "Описание загружено", "Последняя ошибка", "Ссылка",
        ]
        queue_sheet.append(queue_headers)
        for item in (queue_items or []):
            queue_id = _strip_text(item.get("vacancy_id") or "")
            queue_url = _clean_url(item.get("url") or "", queue_id)
            queue_sheet.append([
                _strip_text(item.get("queue_status") or ""),
                round(float(item.get("priority_score") or 0.0), 2),
                _strip_text(item.get("title") or ""),
                _strip_text(item.get("company") or ""),
                _clean_area(_strip_text(item.get("city") or item.get("area") or "")),
                _strip_text(item.get("salary") or ""),
                queue_id,
                int(item.get("attempts") or 0),
                _strip_text(item.get("first_seen_at") or ""),
                _strip_text(item.get("last_seen_at") or ""),
                _strip_text(item.get("last_attempt_at") or ""),
                _strip_text(item.get("loaded_at") or ""),
                _strip_text(item.get("last_error") or ""),
                queue_url,
            ])

        history_sheet = wb.create_sheet("История запусков")
        history_sheet.append([
            "Дата / время", "Команда", "RUN_ID", "Статус", "Время выполнения",
            "Найдено вакансий", "Прошло порог", "Ошибки запросов", "Лог",
        ])
        logs_dir = Path(str(self.settings.paths.get("logs_dir", "logs")))
        if logs_dir.exists():
            history_rows = []
            for log_file in logs_dir.glob("*.log"):
                try:
                    log_text = log_file.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                run_matches = re.findall(
                    r"RUN_ID=([^ |]+)\s*\|\s*COMMAND=([^ |]+)\s*\|\s*STATUS=([^ |\n]+)",
                    log_text,
                )
                if not run_matches:
                    continue
                run_id, command, run_status = run_matches[-1]
                first_line = next((line for line in log_text.splitlines() if re.match(r"\d{4}-\d{2}-\d{2} ", line)), "")
                timestamp = first_line[:19] if first_line else ""
                elapsed_match = re.search(r"Время: всего ([0-9.]+ сек)", log_text)
                score_match = re.search(r"Скоринг: всего=(\d+).*?прошло порог >=[0-9.]+: (\d+)", log_text)
                query_match = re.search(r"Поисковые запросы: всего=(\d+) \| с ошибками=(\d+)", log_text)
                history_rows.append([
                    timestamp, command, run_id, run_status,
                    elapsed_match.group(1) if elapsed_match else "",
                    score_match.group(1) if score_match else "",
                    score_match.group(2) if score_match else "",
                    query_match.group(2) if query_match else "",
                    str(log_file),
                ])
            history_rows.sort(key=lambda row: row[0], reverse=True)
            for row in history_rows:
                history_sheet.append(row)

        quality = wb.create_sheet("Контроль качества")
        quality_headers = ["Проблема / маркер", "Вакансия", "Компания", "Баллы", "Статус", "Дата публикации", "Ссылка", "ID"]
        quality.append(quality_headers)
        for item in enriched:
            issues = []
            if not str(item.get("salary") or "").strip() and item.get("salary_from") is None and item.get("salary_to") is None:
                issues.append("Зарплата не указана")
            if not str(item.get("raw_text") or "").strip():
                issues.append("Описание не загружено")
            if not str(item.get("published_at") or "").strip():
                issues.append("Дата публикации не определена")
            if re.search(r"языковой риск", str(item.get("matched_keywords") or item.get("reasons") or ""), re.IGNORECASE):
                issues.append("Языковой риск")
            vid = _strip_text(item.get("vacancy_id") or "")
            url = _clean_url(item.get("url") or "", vid)
            if not url:
                issues.append("Нет ссылки на вакансию")
            for issue in issues:
                quality.append([
                    issue, _strip_text(item.get("title") or ""), _strip_text(item.get("company") or ""),
                    round(_score_val(item), 2), _normalize_status(item.get("status")),
                    _strip_text(item.get("published_at") or ""), url, vid,
                ])

        application_sheet = wb.create_sheet("Подготовка отклика")
        application_headers = [
            "Баллы", "Вакансия", "Компания", "Ссылка", "Основное резюме",
            "Дополнительные резюме", "Почему выбрано", "Подходящие факты из реестра",
            "Требует внимания", "Описание вакансии", "Статус проверки",
            "Черновик сопроводительного", "Использованные факты", "Предупреждения проверки",
            "Статус черновика",
        ]
        application_sheet.append(application_headers)
        try:
            facts_registry = load_candidate_facts()
            application_plans = build_application_plans(
                priority, facts_registry, min_score=min_export
            )
            for plan in application_plans:
                draft = (application_drafts or {}).get(str(plan["vacancy_id"]), {})
                application_sheet.append([
                    plan["score"], plan["title"], plan["company"], plan["url"],
                    plan["primary_resume"], plan["secondary_resumes"], plan["reason"],
                    plan["facts"], plan["gaps"], plan["description_status"],
                    plan["review_status"], draft.get("letter", ""),
                    "; ".join(draft.get("used_fact_ids", [])),
                    "\n".join(draft.get("warnings", [])),
                    draft.get("status", "Черновик ещё не создавался"),
                ])
        except (OSError, ValueError, TypeError) as exc:
            application_sheet.append([
                "Не удалось сформировать планы откликов", str(exc)
            ])

        header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True)
        link_font = Font(color="0563C1", underline="single")
        priority_fills = {
            "high": PatternFill(start_color="E2F0D9", end_color="E2F0D9", fill_type="solid"),
            "medium": PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid"),
            "low": PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid"),
        }
        for ws in wb.worksheets:
            ws.freeze_panes = "A2"
            ws.sheet_view.showGridLines = False
            for cell in ws[1]:
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(vertical="center", wrap_text=True)
            ws.row_dimensions[1].height = 32
            if ws.max_row > 1 and ws.title != "Сводка":
                ws.auto_filter.ref = ws.dimensions
            for row in ws.iter_rows(min_row=2):
                for cell in row:
                    cell.alignment = Alignment(vertical="top", wrap_text=True)
                if ws.title in {"Высокий приоритет", "Стоит посмотреть", "Нужна проверка", "Низкая вероятность", "Все вакансии", "По профилям", "Обработанные"}:
                    row[1].fill = priority_fills.get(str(row[1].value).lower(), PatternFill(fill_type=None))
                    url = str(row[25].value or "").strip()
                    if url.startswith(("https://", "http://")):
                        row[3].hyperlink = url
                        row[3].font = link_font
                        row[26].hyperlink = url
                        row[26].font = link_font
                elif ws.title == "Очередь загрузки":
                    url = str(row[13].value or "").strip()
                    if url.startswith(("https://", "http://")):
                        row[13].hyperlink = url
                        row[13].font = link_font
                elif ws.title == "История запусков":
                    pass
                elif ws.title == "Контроль качества":
                    url = str(row[6].value or "").strip()
                    if url.startswith(("https://", "http://")):
                        row[6].hyperlink = url
                        row[6].font = link_font
                elif ws.title == "Подготовка отклика":
                    url = str(row[3].value or "").strip()
                    if url.startswith(("https://", "http://")):
                        row[1].hyperlink = url
                        row[1].font = link_font
                        row[3].hyperlink = url
                        row[3].font = link_font

        widths = {
            "A": 10, "B": 12, "C": 12, "D": 38, "E": 26, "F": 24, "G": 13, "H": 13,
            "I": 13, "J": 20, "K": 16, "L": 14, "M": 16, "N": 14, "O": 20, "P": 32,
            "Q": 15, "R": 15, "S": 15, "T": 15, "U": 15, "V": 36, "W": 48, "X": 48,
            "Y": 60, "Z": 40, "AA": 16, "AB": 14,
        }
        for ws in (ws_priority, ws_look, ws_review, ws_low, ws_all, ws_profiles, ws_handled):
            for col, width in widths.items():
                ws.column_dimensions[col].width = width
        for col, width in {
            "A": 18, "B": 16, "C": 38, "D": 26, "E": 20, "F": 24, "G": 16,
            "H": 12, "I": 24, "J": 24, "K": 24, "L": 24, "M": 64, "N": 42,
        }.items():
            queue_sheet.column_dimensions[col].width = width
        for col, width in {
            "A": 22, "B": 14, "C": 24, "D": 16, "E": 18, "F": 16, "G": 14,
            "H": 14, "I": 56,
        }.items():
            history_sheet.column_dimensions[col].width = width
        for col, width in {
            "A": 10, "B": 38, "C": 26, "D": 42, "E": 38, "F": 42,
            "G": 58, "H": 72, "I": 64, "J": 34, "K": 20,
            "L": 80, "M": 24, "N": 64, "O": 28,
        }.items():
            application_sheet.column_dimensions[col].width = width
        summary.column_dimensions["A"].width = 42
        summary.column_dimensions["B"].width = 34
        summary.column_dimensions["C"].width = 14
        summary.column_dimensions["D"].width = 36
        summary.column_dimensions["E"].width = 42
        for col, width in {"A": 30, "B": 40, "C": 28, "F": 18, "G": 42, "H": 16}.items():
            quality.column_dimensions[col].width = width
        for row_idx in range(2, summary.max_row + 1):
            cell = summary.cell(row=row_idx, column=5)
            url = str(cell.value or "").strip()
            if url.startswith(("https://", "http://")):
                cell.hyperlink = url
                cell.font = link_font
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