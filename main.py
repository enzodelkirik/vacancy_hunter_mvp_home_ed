from __future__ import annotations

import argparse
import logging
import re
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from config import Settings
from database import VacancyDatabase
from hh_search import HHSearcher
from report import ReportGenerator
from scoring import VacancyScorer
from application_assistant.drafting import DraftingError, generate_cover_letter
from application_assistant.ollama_client import OllamaClient, OllamaError, OllamaTimeoutError
from application_assistant.planning import build_application_plans, load_candidate_facts
from application_assistant.selector import select_candidate_profile


def _new_run_id() -> str:
    """Return a filesystem-safe timestamp with microseconds to avoid collisions."""
    return datetime.now().strftime("%Y%m%d_%H%M%S_%f")


def setup_logging(
    log_dir: str | Path = "logs",
    command: str = "run",
    run_id: str | None = None,
) -> Path:
    target_dir = Path(log_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    run_id = run_id or _new_run_id()
    log_path = target_dir / f"{command}_{run_id}.log"

    root_logger = logging.getLogger()
    for handler in root_logger.handlers[:]:
        handler.close()
        root_logger.removeHandler(handler)
    root_logger.setLevel(logging.INFO)

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)

    file_handler = logging.FileHandler(log_path, mode="x", encoding="utf-8")
    file_handler.setFormatter(formatter)

    root_logger.addHandler(stream_handler)
    root_logger.addHandler(file_handler)
    return log_path


def _run_id_from_log(log_path: Path, command: str) -> str:
    prefix = f"{command}_"
    name = log_path.stem
    if name.startswith(prefix):
        return name[len(prefix):]
    return _new_run_id()


def _report_paths(settings: Settings, run_id: str) -> tuple[Path, Path]:
    excel_default = Path(str(settings.paths.get("excel_path", "output/vacancies_mvp.xlsx")))
    report_dir = excel_default.parent / "runs"
    report_stem = f"VacancyHunter_{run_id}"
    return report_dir / f"{report_stem}.xlsx", report_dir / f"{report_stem}.md"


def _extract_reason_tags(reasons_text: str) -> list[str]:
    if not reasons_text:
        return []
    tags: list[str] = []
    for part in reasons_text.split(";"):
        item = part.strip()
        if not item:
            continue
        if item.startswith(("стоп ", "ниже ", "размытая ", "профиль:")):
            tag = re.sub(r"\s*\([^)]*\)$", "", item).strip()
            if not tag.startswith("профиль:"):
                tags.append(tag)
    return tags


def _log_summary(
    command: str,
    started_monotonic: float,
    search_elapsed: float,
    load_elapsed: float,
    score_elapsed: float,
    search_stats: dict[str, Any],
    scored_items: list[dict[str, Any]],
    min_export_score: float,
    log_path: Path,
) -> None:
    total_elapsed = time.monotonic() - started_monotonic
    prio_counts = Counter(str(item.get("priority") or "low").lower() for item in scored_items)
    exported_count = sum(
        1
        for item in scored_items
        if float(item.get("total_score", item.get("score", 0.0)) or 0.0) >= min_export_score
    )
    reason_counter: Counter[str] = Counter()
    for item in scored_items:
        for tag in _extract_reason_tags(str(item.get("reasons") or item.get("matched_keywords") or "")):
            reason_counter[tag] += 1

    logging.info("=" * 72)
    logging.info("АВТОСВОДКА ПРОГОНА (%s) | Лог: %s", command, log_path)
    logging.info(
        "Время: всего %.1f сек (поиск: %.1f сек | карточки: %.1f сек | скоринг/отчёт: %.1f сек)",
        total_elapsed,
        search_elapsed,
        load_elapsed,
        score_elapsed,
    )
    if search_stats:
        logging.info(
            "Отбор карточек: уникальных=%s | отсеяно по заголовку=%s | пропущено из БД=%s | загружено=%s",
            search_stats.get("unique_total", 0),
            search_stats.get("title_excluded", 0),
            search_stats.get("skipped_existing", 0),
            search_stats.get("loaded_count", 0),
        )
        logging.info(
            "Поисковые запросы: всего=%s | с ошибками=%s | отложено карточек=%s | лимит за прогон=%s",
            search_stats.get("query_count", 0),
            search_stats.get("failed_query_count", 0),
            search_stats.get("deferred_count", 0),
            search_stats.get("max_cards_per_run", 0),
        )
        logging.info(
            "Загрузка описаний: ошибок=%s",
            search_stats.get("detail_failed_count", 0),
        )
    logging.info(
        "Скоринг: всего=%s | high=%s | medium=%s | low=%s | прошло порог >=%g: %s",
        len(scored_items),
        prio_counts.get("high", 0),
        prio_counts.get("medium", 0),
        prio_counts.get("low", 0),
        min_export_score,
        exported_count,
    )
    if reason_counter:
        top_tags = ", ".join(f"{k} ({v})" for k, v in reason_counter.most_common(6))
        logging.info("Частые штрафы/маркеры: %s", top_tags)
    logging.info("=" * 72)


def run_search(settings: Settings, log_path: Path, run_id: str | None = None) -> bool:
    t0 = time.monotonic()
    run_id = run_id or _run_id_from_log(log_path, "search")
    logging.info("RUN_ID=%s | COMMAND=search | STATUS=STARTED", run_id)

    db = VacancyDatabase(settings.paths.db_path)
    searcher = HHSearcher(settings)
    scorer = VacancyScorer(settings)
    reporter = ReportGenerator(settings)

    existing_ids = db.get_existing_ids_with_details()
    pending_candidates = db.get_pending_queue()
    t_search_start = time.monotonic()
    found_vacancies, search_stats = searcher.search_all_with_stats(
        skip_ids=existing_ids,
        queued_candidates=pending_candidates,
        on_discovered=db.enqueue_candidates,
        ranker=lambda item: (
            float((preview := scorer.score(item)).get("dimension_scores", {}).get("professional_fit", 0.0)) * 0.65
            + float(preview.get("dimension_scores", {}).get("industry_affinity", 0.0)) * 0.25
            + float(preview.get("dimension_scores", {}).get("critical_requirements", 50.0)) * 0.10
        ),
    )
    search_elapsed = time.monotonic() - t_search_start

    query_count = int(search_stats.get("query_count", 0) or 0)
    failed_query_count = int(search_stats.get("failed_query_count", 0) or 0)
    if query_count > 0 and failed_query_count >= query_count:
        logging.error(
            "ПОИСК НЕ УДАЛСЯ: все %s поисковых запросов завершились ошибкой. "
            "База данных и существующие отчёты не изменены.",
            query_count,
        )
        for failure in search_stats.get("failed_queries", []):
            logging.error(
                "Не выполнен запрос HH.ru '%s': %s",
                failure.get("query", ""),
                failure.get("error", "неизвестная ошибка"),
            )
        logging.error("RUN_ID=%s | COMMAND=search | STATUS=FAILED", run_id)
        return False

    load_elapsed = float(search_stats.get("load_elapsed", 0.0))

    t_score_start = time.monotonic()
    saved_count = 0
    batch_scored: list[dict[str, Any]] = []
    for vacancy in found_vacancies:
        score_data = scorer.score(vacancy)
        merged = {**vacancy, **score_data}
        db.upsert_vacancy(merged)
        if int(vacancy.get("details_loaded") or 0) == 1 or str(vacancy.get("raw_text") or "").strip():
            db.mark_queue_loaded(str(vacancy.get("vacancy_id") or ""))
        else:
            db.mark_queue_failed(
                str(vacancy.get("vacancy_id") or ""),
                "Описание не удалось загрузить; вакансия оставлена в очереди для повторной попытки.",
            )
        batch_scored.append(merged)
        saved_count += 1

    logging.info("Сохранено/обновлено вакансий в БД: %s", saved_count)
    queue_stats = db.get_queue_stats()
    logging.info(
        "Постоянная очередь описаний: ожидают=%s | загружено=%s",
        queue_stats.get("pending", 0),
        queue_stats.get("loaded", 0),
    )

    all_vacancies = db.get_all_vacancies()
    excel_path, report_path = _report_paths(settings, run_id)
    excel_path = reporter.export_excel(
        all_vacancies, excel_path, queue_items=db.get_queue_items()
    )
    report_path = reporter.export_markdown(all_vacancies, report_path)
    score_elapsed = time.monotonic() - t_score_start

    logging.info("Исторический Excel-отчёт создан: %s", excel_path)
    logging.info("Исторический Markdown-отчёт создан: %s", report_path)

    _log_summary(
        command="search",
        started_monotonic=t0,
        search_elapsed=search_elapsed,
        load_elapsed=load_elapsed,
        score_elapsed=score_elapsed,
        search_stats=search_stats,
        scored_items=batch_scored or all_vacancies,
        min_export_score=float(settings.scoring.get("min_score_to_export", 20)),
        log_path=log_path,
    )
    detail_failed_count = int(search_stats.get("detail_failed_count", 0) or 0)
    status = "PARTIAL" if failed_query_count > 0 or detail_failed_count > 0 else "SUCCESS"
    logging.info("RUN_ID=%s | COMMAND=search | STATUS=%s", run_id, status)
    return True


def run_queue_backfill(settings: Settings, log_path: Path, run_id: str | None = None) -> None:
    """Backfill the persistent description queue from the existing database only."""
    run_id = run_id or _run_id_from_log(log_path, "queue-backfill")
    logging.info("RUN_ID=%s | COMMAND=queue-backfill | STATUS=STARTED", run_id)
    db = VacancyDatabase(settings.paths.db_path)
    vacancies = db.get_all_vacancies(include_handled=False)
    eligible_count = sum(
        1 for item in vacancies
        if not str(item.get("raw_text") or "").strip()
        and int(item.get("details_loaded") or 0) != 1
    )
    queued_count = db.backfill_missing_descriptions(vacancies)
    stats = db.get_queue_stats()
    logging.info(
        "Очередь дополнена из существующей БД: подходящих=%s | обработано=%s | ожидают=%s | загружено=%s",
        eligible_count, queued_count, stats.get("pending", 0), stats.get("loaded", 0),
    )
    logging.info("Скоринг, статусы вакансий и данные HH.ru не изменялись.")
    logging.info("RUN_ID=%s | COMMAND=queue-backfill | STATUS=SUCCESS", run_id)


def run_queue_load(settings: Settings, log_path: Path, run_id: str | None = None) -> None:
    """Load descriptions from the persistent queue without running HH search queries."""
    run_id = run_id or _run_id_from_log(log_path, "queue-load")
    logging.info("RUN_ID=%s | COMMAND=queue-load | STATUS=STARTED", run_id)

    db = VacancyDatabase(settings.paths.db_path)
    max_cards_per_run = int(settings.search.get("max_cards_per_run", 300))
    pending = db.get_pending_queue(
        limit=max_cards_per_run if max_cards_per_run > 0 else None
    )
    if not pending:
        logging.info("В очереди нет ожидающих вакансий; загрузка не требуется.")
        logging.info("RUN_ID=%s | COMMAND=queue-load | STATUS=SUCCESS", run_id)
        return

    searcher = HHSearcher(settings)
    scorer = VacancyScorer(settings)
    loaded_count = 0
    failed_count = 0

    for index, vacancy in enumerate(pending, start=1):
        vacancy_id = str(vacancy.get("vacancy_id") or "")
        try:
            enriched = searcher._load_vacancy_details(vacancy)
            score_data = scorer.score(enriched)
            merged = {**enriched, **score_data}
            db.upsert_vacancy(merged)
            if int(enriched.get("details_loaded") or 0) == 1 or str(enriched.get("raw_text") or "").strip():
                db.mark_queue_loaded(vacancy_id)
                loaded_count += 1
            else:
                db.mark_queue_failed(
                    vacancy_id,
                    "Страница обработана, но описание вакансии пустое; оставлена в очереди.",
                )
                failed_count += 1
            logging.info(
                "Загрузка очереди %s/%s: %s | ID=%s",
                index, len(pending), enriched.get("title", ""), vacancy_id,
            )
        except Exception as exc:
            db.mark_queue_failed(vacancy_id, str(exc))
            failed_count += 1
            logging.exception(
                "Не удалось загрузить описание вакансии ID=%s | URL=%s",
                vacancy_id, vacancy.get("url", ""),
            )
        if index < len(pending):
            searcher._sleep()

    stats = db.get_queue_stats()
    logging.info(
        "Очередь обработана: попыток=%s | загружено=%s | ошибок=%s | осталось ожидать=%s | всего загружено=%s",
        len(pending), loaded_count, failed_count,
        stats.get("pending", 0), stats.get("loaded", 0),
    )
    status = "PARTIAL" if failed_count else "SUCCESS"
    logging.info("RUN_ID=%s | COMMAND=queue-load | STATUS=%s", run_id, status)


def run_report(settings: Settings, log_path: Path, run_id: str | None = None) -> None:
    """Export the current database state without searching or recalculating scores."""
    run_id = run_id or _run_id_from_log(log_path, "report")
    logging.info("RUN_ID=%s | COMMAND=report | STATUS=STARTED", run_id)

    db = VacancyDatabase(settings.paths.db_path)
    reporter = ReportGenerator(settings)
    vacancies = db.get_all_vacancies()
    if not vacancies:
        logging.warning("База данных пуста. Отчёт не создан.")
        logging.info("RUN_ID=%s | COMMAND=report | STATUS=NO_DATA", run_id)
        return

    excel_path, report_path = _report_paths(settings, run_id)
    excel_path = reporter.export_excel(
        vacancies, excel_path, queue_items=db.get_queue_items()
    )
    report_path = reporter.export_markdown(vacancies, report_path)
    logging.info("Экспорт без пересчёта: вакансий=%s", len(vacancies))
    logging.info("Excel-отчёт создан: %s", excel_path)
    logging.info("Markdown-отчёт создан: %s", report_path)
    logging.info("RUN_ID=%s | COMMAND=report | STATUS=SUCCESS", run_id)


def run_rescore(settings: Settings, log_path: Path, run_id: str | None = None) -> None:
    t0 = time.monotonic()
    run_id = run_id or _run_id_from_log(log_path, "rescore")
    logging.info("RUN_ID=%s | COMMAND=rescore | STATUS=STARTED", run_id)

    db = VacancyDatabase(settings.paths.db_path)
    scorer = VacancyScorer(settings)
    reporter = ReportGenerator(settings)

    all_vacancies = db.get_all_vacancies()
    if not all_vacancies:
        logging.warning("База данных пуста. Сначала выполните команду 'search'.")
        logging.info("RUN_ID=%s | COMMAND=rescore | STATUS=NO_DATA", run_id)
        return

    t_score_start = time.monotonic()
    rescored_items: list[dict[str, Any]] = []
    for vacancy in all_vacancies:
        score_data = scorer.score(vacancy)
        db.update_score(vacancy["vacancy_id"], score_data)
        rescored_items.append({**vacancy, **score_data})

    logging.info("Пересчитано вакансий: %s", len(all_vacancies))

    updated_vacancies = db.get_all_vacancies()
    excel_path, report_path = _report_paths(settings, run_id)
    excel_path = reporter.export_excel(
        updated_vacancies, excel_path, queue_items=db.get_queue_items()
    )
    report_path = reporter.export_markdown(updated_vacancies, report_path)
    score_elapsed = time.monotonic() - t_score_start

    logging.info("Исторический Excel-отчёт создан: %s", excel_path)
    logging.info("Исторический Markdown-отчёт создан: %s", report_path)

    _log_summary(
        command="rescore",
        started_monotonic=t0,
        search_elapsed=0.0,
        load_elapsed=0.0,
        score_elapsed=score_elapsed,
        search_stats={},
        scored_items=rescored_items,
        min_export_score=float(settings.scoring.get("min_score_to_export", 20)),
        log_path=log_path,
    )
    logging.info("RUN_ID=%s | COMMAND=rescore | STATUS=SUCCESS", run_id)



def run_drafts(settings: Settings, log_path: Path, run_id: str | None = None) -> bool:
    """Generate local, fact-grounded cover-letter drafts; never submit applications."""
    started = time.monotonic()
    run_id = run_id or _run_id_from_log(log_path, "drafts")
    db = VacancyDatabase(settings.paths.db_path)
    vacancies = db.get_all_vacancies()
    registry = load_candidate_facts()
    min_score = float(settings.scoring.get("min_score_to_export", 62.0))
    plans = build_application_plans(vacancies, registry, min_score=min_score, max_facts=8)

    assistant_cfg = settings.application_assistant
    ollama_cfg = assistant_cfg.get("ollama", {})
    drafting_cfg = assistant_cfg.get("drafting", {})
    try:
        max_vacancies = max(1, int(drafting_cfg.get("max_vacancies_per_run", 15)))
    except (TypeError, ValueError):
        max_vacancies = 15

    client = OllamaClient(
        base_url=str(ollama_cfg.get("base_url", "http://127.0.0.1:11434")),
        model=str(ollama_cfg.get("model", "qwen3:4b")),
        timeout_seconds=int(ollama_cfg.get("timeout_seconds", 240)),
        temperature=float(ollama_cfg.get("temperature", 0.2)),
        num_predict=int(ollama_cfg.get("num_predict", 450)),
        think=bool(ollama_cfg.get("think", False)),
        keep_alive=str(ollama_cfg.get("keep_alive", "10m")),
    )

    vacancy_by_id = {
        str(item.get("vacancy_id") or ""): item
        for item in vacancies
    }
    drafts: dict[str, dict[str, Any]] = {}

    try:
        client.check_available()
    except (OllamaError, ValueError) as exc:
        message = str(exc)
        logging.error("Локальная модель недоступна: %s", message)
        for plan in plans:
            drafts[str(plan["vacancy_id"])] = {
                "letter": "",
                "used_fact_ids": [],
                "warnings": [message],
                "status": "Черновик не создан — Ollama недоступен",
            }
    else:
        for index, plan in enumerate(plans):
            vacancy_id = str(plan["vacancy_id"])
            if index >= max_vacancies:
                drafts[vacancy_id] = {
                    "letter": "",
                    "used_fact_ids": [],
                    "warnings": [f"Лимит запуска — {max_vacancies} вакансий; перенесено на следующий запуск."],
                    "status": "Отложено до следующего запуска",
                }
                continue

            vacancy = vacancy_by_id.get(vacancy_id, {})
            if not str(vacancy.get("raw_text") or "").strip():
                drafts[vacancy_id] = {
                    "letter": "",
                    "used_fact_ids": [],
                    "warnings": ["Описание вакансии не загружено; письмо не создавалось."],
                    "status": "Пропущено — нет описания вакансии",
                }
                continue

            selection = select_candidate_profile(
                {
                    "vacancy_id": vacancy_id,
                    "title": vacancy.get("title"),
                    "description": vacancy.get("raw_text"),
                },
                registry,
                max_facts=8,
            )
            if not selection.get("selected_facts"):
                drafts[vacancy_id] = {
                    "letter": "",
                    "used_fact_ids": [],
                    "warnings": ["Нет подходящих проверенных фактов; требуется ручная оценка."],
                    "status": "Пропущено — нет релевантных фактов",
                }
                continue

            try:
                draft = generate_cover_letter(client, vacancy, selection)
                drafts[vacancy_id] = draft
                logging.info(
                    "Черновик %s: %s | использовано фактов=%s | предупреждений=%s",
                    vacancy_id,
                    draft["status"],
                    len(draft["used_fact_ids"]),
                    len(draft["warnings"]),
                )
            except OllamaTimeoutError as exc:
                drafts[vacancy_id] = {
                    "letter": "",
                    "used_fact_ids": [],
                    "warnings": [str(exc)],
                    "status": "Ошибка генерации — тайм-аут модели",
                }
                logging.error("Тайм-аут при подготовке черновика для вакансии %s: %s", vacancy_id, exc)
                remaining_plans = plans[index + 1:]
                for remaining_plan in remaining_plans:
                    remaining_id = str(remaining_plan["vacancy_id"])
                    drafts[remaining_id] = {
                        "letter": "",
                        "used_fact_ids": [],
                        "warnings": [
                            "Генерация остановлена после тайм-аута локальной модели. "
                            "Повторный запуск будет выполнен отдельно, чтобы не тратить время на серию одинаковых ожиданий."
                        ],
                        "status": "Отложено — остановлено после тайм-аута модели",
                    }
                logging.warning(
                    "Генерация остановлена: после тайм-аута не отправляем модели следующие %s вакансий.",
                    len(remaining_plans),
                )
                break
            except (DraftingError, OllamaError, ValueError, TypeError) as exc:
                drafts[vacancy_id] = {
                    "letter": "",
                    "used_fact_ids": [],
                    "warnings": [str(exc)],
                    "status": "Ошибка генерации — требуется проверка",
                }
                logging.error("Не удалось подготовить черновик для вакансии %s: %s", vacancy_id, exc)

    reporter = ReportGenerator(settings)
    excel_path, report_path = _report_paths(settings, run_id)
    excel_path = reporter.export_excel(
        vacancies, excel_path, application_drafts=drafts, queue_items=db.get_queue_items()
    )
    report_path = reporter.export_markdown(vacancies, report_path)

    ready_count = sum(bool(item.get("letter")) for item in drafts.values())
    warning_count = sum(bool(item.get("warnings")) for item in drafts.values())
    logging.info("Черновиков с текстом: %s | записей с предупреждениями: %s", ready_count, warning_count)
    logging.info("Архивный Excel с черновиками создан: %s", excel_path)
    logging.info("Markdown-отчёт создан: %s", report_path)
    logging.info(
        "RUN_ID=%s | COMMAND=drafts | STATUS=%s | ELAPSED=%.1f сек",
        run_id,
        "SUCCESS" if ready_count or not plans else "PARTIAL",
        time.monotonic() - started,
    )
    return True

def run_reset(settings: Settings, log_path: Path) -> None:
    targets = [
        Path(settings.paths.db_path),
        Path(settings.paths.excel_path),
        Path(settings.paths.report_path),
    ]
    for target in targets:
        if target.exists():
            target.unlink()
            logging.info("Удалён файл: %s", target)
        else:
            logging.info("Файл не найден (пропущен): %s", target)
    logging.info("Исторические отчёты в каталоге runs/ и прежние логи сохранены.")
    logging.info("Сброс завершён. Лог сохранён: %s", log_path)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="HH vacancy collector and scorer")
    parser.add_argument("--config", default="config.json", help="Путь к config.json")
    parser.add_argument("--log-dir", default="logs", help="Каталог для автоматических логов")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("search", help="Поиск и загрузка новых вакансий")
    subparsers.add_parser("report", help="Экспорт текущей БД в отчёт без поиска и пересчёта")
    subparsers.add_parser("queue-backfill", help="Добавить старые вакансии без описаний в постоянную очередь")
    subparsers.add_parser("queue-load", help="Загрузить описания из очереди без запуска поиска HH.ru")
    subparsers.add_parser("rescore", help="Пересчёт баллов и отчётов по существующей БД")
    subparsers.add_parser("drafts", help="Подготовка черновиков писем через локальный Ollama")
    subparsers.add_parser("reset", help="Удаление БД и текущих отчётов")
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    run_id = _new_run_id()
    log_path = setup_logging(log_dir=args.log_dir, command=args.command, run_id=run_id)

    logging.info("RUN_ID=%s | COMMAND=%s | STATUS=STARTED", run_id, args.command)
    try:
        settings = Settings.load(args.config)

        if args.command == "search":
            if not run_search(settings, log_path, run_id):
                raise SystemExit(2)
        elif args.command == "report":
            run_report(settings, log_path, run_id)
        elif args.command == "queue-backfill":
            run_queue_backfill(settings, log_path, run_id)
        elif args.command == "queue-load":
            run_queue_load(settings, log_path, run_id)
        elif args.command == "rescore":
            run_rescore(settings, log_path, run_id)
        elif args.command == "drafts":
            if not run_drafts(settings, log_path, run_id):
                raise SystemExit(2)
        elif args.command == "reset":
            run_reset(settings, log_path)
            logging.info("RUN_ID=%s | COMMAND=reset | STATUS=SUCCESS", run_id)
    except SystemExit:
        raise
    except Exception:
        logging.exception("RUN_ID=%s | COMMAND=%s | STATUS=FAILED | STAGE=main", run_id, args.command)
        raise


if __name__ == "__main__":
    main()
