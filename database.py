from __future__ import annotations

import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


VALID_STATUSES = {"new", "applied", "rejected", "skip", "hold"}


def normalize_company_title_key(company: Any, title: Any) -> str:
    c = re.sub(r"\s+", " ", str(company or "").strip().lower())
    t = re.sub(r"\s+", " ", str(title or "").strip().lower())
    return f"{c}||{t}"


class VacancyDatabase:
    def __init__(self, db_path: str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        """Commit/rollback transaction and always close the SQLite handle."""
        conn = self._connect()
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connection() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS vacancies (
                    vacancy_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    company TEXT DEFAULT '',
                    salary TEXT DEFAULT '',
                    salary_from INTEGER,
                    salary_to INTEGER,
                    salary_currency TEXT DEFAULT '',
                    salary_gross INTEGER,
                    area TEXT DEFAULT '',
                    experience TEXT DEFAULT '',
                    employment TEXT DEFAULT '',
                    schedule TEXT DEFAULT '',
                    published_at TEXT DEFAULT '',
                    url TEXT NOT NULL,
                    source_queries TEXT DEFAULT '[]',
                    raw_text TEXT DEFAULT '',
                    details_loaded INTEGER DEFAULT 0,
                    total_score REAL DEFAULT 0,
                    priority TEXT DEFAULT 'low',
                    recommended_resume TEXT DEFAULT '',
                    recommended_resume_title TEXT DEFAULT '',
                    profile_scores TEXT DEFAULT '{}',
                    matched_keywords TEXT DEFAULT '',
                    stopwords TEXT DEFAULT '',
                    scoring_version TEXT DEFAULT '',
                    status TEXT DEFAULT 'new',
                    date_found TEXT DEFAULT '',
                    date_reviewed TEXT DEFAULT '',
                    updated_at TEXT DEFAULT '',
                    dimension_scores TEXT DEFAULT '{}',
                    critical_requirements TEXT DEFAULT '[]',
                    critical_warnings TEXT DEFAULT '[]',
                    candidate_evidence_ids TEXT DEFAULT '[]',
                    selected_candidate_facts TEXT DEFAULT '[]'
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS reviewed_registry (
                    registry_key TEXT PRIMARY KEY,
                    vacancy_id TEXT DEFAULT '',
                    company TEXT DEFAULT '',
                    title TEXT DEFAULT '',
                    status TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_vacancies_score ON vacancies(total_score DESC)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_vacancies_status ON vacancies(status)")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS vacancy_queue (
                    vacancy_id TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    priority_score REAL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'pending',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    last_attempt_at TEXT DEFAULT '',
                    loaded_at TEXT DEFAULT '',
                    last_error TEXT DEFAULT ''
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_vacancy_queue_pending ON vacancy_queue(status, priority_score DESC, first_seen_at)")
            existing_columns = {str(row["name"]) for row in conn.execute("PRAGMA table_info(vacancies)").fetchall()}
            migrations = {
                "dimension_scores": "TEXT DEFAULT '{}'",
                "critical_requirements": "TEXT DEFAULT '[]'",
                "critical_warnings": "TEXT DEFAULT '[]'",
                "candidate_evidence_ids": "TEXT DEFAULT '[]'",
                "selected_candidate_facts": "TEXT DEFAULT '[]'",
            }
            for column, sql_type in migrations.items():
                if column not in existing_columns:
                    conn.execute(f"ALTER TABLE vacancies ADD COLUMN {column} {sql_type}")

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")

    @staticmethod
    def _normalize_status(status: Any) -> str:
        st = str(status or "new").strip().lower()
        return st if st in VALID_STATUSES else "new"

    def get_existing_ids_with_details(self) -> set[str]:
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT vacancy_id FROM vacancies WHERE raw_text != '' OR details_loaded = 1"
            ).fetchall()
        return {str(r["vacancy_id"]) for r in rows}

    def get_reviewed_company_title_map(self) -> dict[str, str]:
        mapping: dict[str, str] = {}
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT company, title, status FROM vacancies WHERE COALESCE(status, 'new') != 'new'"
            ).fetchall()
            for r in rows:
                k = normalize_company_title_key(r["company"], r["title"])
                if k != "||":
                    mapping[k] = self._normalize_status(r["status"])

            reg_rows = conn.execute("SELECT registry_key, company, title, status FROM reviewed_registry").fetchall()
            for r in reg_rows:
                st = self._normalize_status(r["status"])
                if st != "new":
                    k = r["registry_key"] or normalize_company_title_key(r["company"], r["title"])
                    if k and k != "||":
                        mapping[k] = st
        return mapping

    def set_status(self, vacancy_id: str, status: str) -> None:
        norm = self._normalize_status(status)
        now = self._now_iso()
        reviewed = now if norm != "new" else ""
        with self._connection() as conn:
            row = conn.execute(
                "SELECT vacancy_id, company, title FROM vacancies WHERE vacancy_id = ?",
                (str(vacancy_id),),
            ).fetchone()
            conn.execute(
                """
                UPDATE vacancies
                SET status = ?, date_reviewed = CASE WHEN ? != '' THEN ? ELSE date_reviewed END, updated_at = ?
                WHERE vacancy_id = ?
                """,
                (norm, reviewed, reviewed, now, str(vacancy_id)),
            )
            if row and norm != "new":
                key = normalize_company_title_key(row["company"], row["title"])
                if key != "||":
                    conn.execute(
                        """
                        INSERT INTO reviewed_registry (registry_key, vacancy_id, company, title, status, reviewed_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        ON CONFLICT(registry_key) DO UPDATE SET
                            vacancy_id = excluded.vacancy_id,
                            status = excluded.status,
                            reviewed_at = excluded.reviewed_at
                        """,
                        (key, str(vacancy_id), str(row["company"] or ""), str(row["title"] or ""), norm, now),
                    )

    def set_statuses_bulk(self, mapping: dict[str, str]) -> int:
        updated = 0
        for vid, st in mapping.items():
            self.set_status(str(vid), str(st))
            updated += 1
        return updated

    def upsert_vacancy(self, item: dict[str, Any]) -> None:
        vid = str(item["vacancy_id"])
        now = self._now_iso()
        source_queries = item.get("source_queries", [])
        if not isinstance(source_queries, str):
            source_queries = json.dumps(source_queries, ensure_ascii=False)

        profile_scores = item.get("profile_scores", {})
        if not isinstance(profile_scores, str):
            profile_scores = json.dumps(profile_scores, ensure_ascii=False)

        dimension_scores = item.get("dimension_scores", {})
        critical_requirements = item.get("critical_requirements", [])
        critical_warnings = item.get("critical_warnings", [])
        candidate_evidence_ids = item.get("candidate_evidence_ids", [])
        selected_candidate_facts = item.get("selected_candidate_facts", [])
        serialized_dimensions = dimension_scores if isinstance(dimension_scores, str) else json.dumps(dimension_scores, ensure_ascii=False)
        serialized_critical = critical_requirements if isinstance(critical_requirements, str) else json.dumps(critical_requirements, ensure_ascii=False)
        serialized_warnings = critical_warnings if isinstance(critical_warnings, str) else json.dumps(critical_warnings, ensure_ascii=False)
        serialized_evidence = candidate_evidence_ids if isinstance(candidate_evidence_ids, str) else json.dumps(candidate_evidence_ids, ensure_ascii=False)
        serialized_facts = selected_candidate_facts if isinstance(selected_candidate_facts, str) else json.dumps(selected_candidate_facts, ensure_ascii=False)
        raw_text = str(item.get("raw_text") or "")
        details_loaded = 1 if raw_text.strip() else int(item.get("details_loaded") or 0)
        total_score = float(item.get("total_score", item.get("score", 0.0)) or 0.0)
        salary_gross_raw = item.get("salary_gross")
        salary_gross = 1 if salary_gross_raw is True else (0 if salary_gross_raw is False else None)

        company_str = str(item.get("company") or "")
        title_str = str(item.get("title") or "")
        ct_key = normalize_company_title_key(company_str, title_str)

        with self._connection() as conn:
            existing = conn.execute(
                "SELECT status, date_found, date_reviewed FROM vacancies WHERE vacancy_id = ?",
                (vid,),
            ).fetchone()

            reg_row = None
            if ct_key != "||":
                reg_row = conn.execute(
                    "SELECT status FROM reviewed_registry WHERE registry_key = ?",
                    (ct_key,),
                ).fetchone()

            if existing:
                prev_status = self._normalize_status(existing["status"])
                incoming_status = self._normalize_status(item.get("status"))
                status = incoming_status if "status" in item and incoming_status != "new" else prev_status
                if status == "new" and reg_row:
                    status = self._normalize_status(reg_row["status"])
                date_found = existing["date_found"] or now
                date_reviewed = existing["date_reviewed"] or (now if status != "new" else "")
            else:
                incoming_status = self._normalize_status(item.get("status"))
                if incoming_status != "new":
                    status = incoming_status
                elif reg_row:
                    status = self._normalize_status(reg_row["status"])
                else:
                    status = "new"
                date_found = item.get("date_found") or now
                date_reviewed = item.get("date_reviewed") or (now if status != "new" else "")

            conn.execute(
                """
                INSERT INTO vacancies (
                    vacancy_id, title, company, salary, salary_from, salary_to,
                    salary_currency, salary_gross, area, experience, employment,
                    schedule, published_at, url, source_queries, raw_text,
                    details_loaded, total_score, priority, recommended_resume,
                    recommended_resume_title, profile_scores, matched_keywords,
                    stopwords, scoring_version, status, date_found, date_reviewed, updated_at,
                    dimension_scores, critical_requirements, critical_warnings,
                    candidate_evidence_ids, selected_candidate_facts
                ) VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?
                )
                ON CONFLICT(vacancy_id) DO UPDATE SET
                    title = excluded.title,
                    company = CASE WHEN excluded.company != '' THEN excluded.company ELSE vacancies.company END,
                    salary = CASE WHEN excluded.salary != '' THEN excluded.salary ELSE vacancies.salary END,
                    salary_from = COALESCE(excluded.salary_from, vacancies.salary_from),
                    salary_to = COALESCE(excluded.salary_to, vacancies.salary_to),
                    salary_currency = CASE WHEN excluded.salary_currency != '' THEN excluded.salary_currency ELSE vacancies.salary_currency END,
                    salary_gross = COALESCE(excluded.salary_gross, vacancies.salary_gross),
                    area = CASE WHEN excluded.area != '' THEN excluded.area ELSE vacancies.area END,
                    experience = CASE WHEN excluded.experience != '' THEN excluded.experience ELSE vacancies.experience END,
                    employment = CASE WHEN excluded.employment != '' THEN excluded.employment ELSE vacancies.employment END,
                    schedule = CASE WHEN excluded.schedule != '' THEN excluded.schedule ELSE vacancies.schedule END,
                    published_at = CASE WHEN excluded.published_at != '' THEN excluded.published_at ELSE vacancies.published_at END,
                    url = excluded.url,
                    source_queries = excluded.source_queries,
                    raw_text = CASE WHEN excluded.raw_text != '' THEN excluded.raw_text ELSE vacancies.raw_text END,
                    details_loaded = CASE WHEN excluded.details_loaded = 1 THEN 1 ELSE vacancies.details_loaded END,
                    total_score = excluded.total_score,
                    priority = excluded.priority,
                    recommended_resume = excluded.recommended_resume,
                    recommended_resume_title = excluded.recommended_resume_title,
                    profile_scores = excluded.profile_scores,
                    matched_keywords = excluded.matched_keywords,
                    stopwords = excluded.stopwords,
                    scoring_version = excluded.scoring_version,
                    status = excluded.status,
                    date_reviewed = excluded.date_reviewed,
                    updated_at = excluded.updated_at,
                    dimension_scores = excluded.dimension_scores,
                    critical_requirements = excluded.critical_requirements,
                    critical_warnings = excluded.critical_warnings,
                    candidate_evidence_ids = excluded.candidate_evidence_ids,
                    selected_candidate_facts = excluded.selected_candidate_facts
                """,
                (
                    vid,
                    title_str,
                    company_str,
                    str(item.get("salary") or ""),
                    item.get("salary_from"),
                    item.get("salary_to"),
                    str(item.get("salary_currency") or ""),
                    salary_gross,
                    str(item.get("area") or ""),
                    str(item.get("experience") or ""),
                    str(item.get("employment") or ""),
                    str(item.get("schedule") or ""),
                    str(item.get("published_at") or ""),
                    str(item.get("url") or f"https://hh.ru/vacancy/{vid}"),
                    source_queries,
                    raw_text,
                    details_loaded,
                    total_score,
                    str(item.get("priority") or "low"),
                    str(item.get("recommended_resume") or item.get("best_profile_name") or ""),
                    str(item.get("recommended_resume_title") or item.get("best_profile_name") or ""),
                    profile_scores,
                    str(item.get("matched_keywords") or item.get("reasons") or ""),
                    str(item.get("stopwords") or ""),
                    str(item.get("scoring_version") or ""),
                    status,
                    date_found,
                    date_reviewed,
                    now,
                    serialized_dimensions,
                    serialized_critical,
                    serialized_warnings,
                    serialized_evidence,
                    serialized_facts,
                ),
            )

    def update_score(self, vacancy_id: str, score_data: dict[str, Any]) -> None:
        now = self._now_iso()
        profile_scores = score_data.get("profile_scores", {})
        if not isinstance(profile_scores, str):
            profile_scores = json.dumps(profile_scores, ensure_ascii=False)
        serialized_dimensions = json.dumps(score_data.get("dimension_scores", {}), ensure_ascii=False)
        serialized_critical = json.dumps(score_data.get("critical_requirements", []), ensure_ascii=False)
        serialized_warnings = json.dumps(score_data.get("critical_warnings", []), ensure_ascii=False)
        serialized_evidence = json.dumps(score_data.get("candidate_evidence_ids", []), ensure_ascii=False)
        serialized_facts = json.dumps(score_data.get("selected_candidate_facts", []), ensure_ascii=False)
        total_score = float(score_data.get("total_score", score_data.get("score", 0.0)) or 0.0)

        with self._connection() as conn:
            conn.execute(
                """
                UPDATE vacancies
                SET total_score = ?,
                    priority = ?,
                    recommended_resume = ?,
                    recommended_resume_title = ?,
                    profile_scores = ?,
                    matched_keywords = ?,
                    scoring_version = ?,
                    updated_at = ?,
                    dimension_scores = ?,
                    critical_requirements = ?,
                    critical_warnings = ?,
                    candidate_evidence_ids = ?,
                    selected_candidate_facts = ?
                WHERE vacancy_id = ?
                """,
                (
                    total_score,
                    str(score_data.get("priority") or "low"),
                    str(score_data.get("recommended_resume") or score_data.get("best_profile_name") or ""),
                    str(score_data.get("recommended_resume_title") or score_data.get("best_profile_name") or ""),
                    profile_scores,
                    str(score_data.get("matched_keywords") or score_data.get("reasons") or ""),
                    str(score_data.get("scoring_version") or ""),
                    now,
                    serialized_dimensions,
                    serialized_critical,
                    serialized_warnings,
                    serialized_evidence,
                    serialized_facts,
                    str(vacancy_id),
                ),
            )

    def get_all_vacancies(self, include_handled: bool = True) -> list[dict[str, Any]]:
        query = "SELECT * FROM vacancies"
        if not include_handled:
            query += " WHERE COALESCE(status, 'new') NOT IN ('applied', 'rejected', 'skip', 'hold')"
        query += " ORDER BY total_score DESC"
        with self._connection() as conn:
            rows = conn.execute(query).fetchall()
        return [dict(r) for r in rows]
    def enqueue_candidates(self, items: list[dict[str, Any]]) -> int:
        """Persist every discovered candidate before applying the detail-loading limit."""
        now = self._now_iso()
        inserted = 0
        with self._connection() as conn:
            for item in items:
                vacancy_id = str(item.get("vacancy_id") or "").strip()
                if not vacancy_id:
                    continue
                payload = dict(item)
                priority_score = float(payload.pop("_queue_score", 0.0) or 0.0)
                payload_json = json.dumps(payload, ensure_ascii=False)
                conn.execute("""
                    INSERT INTO vacancy_queue (vacancy_id, payload_json, priority_score, status, attempts, first_seen_at, last_seen_at)
                    VALUES (?, ?, ?, 'pending', 0, ?, ?)
                    ON CONFLICT(vacancy_id) DO UPDATE SET
                        payload_json = excluded.payload_json,
                        priority_score = excluded.priority_score,
                        status = CASE WHEN vacancy_queue.status = 'loaded' THEN 'loaded' ELSE 'pending' END,
                        last_seen_at = excluded.last_seen_at
                """, (vacancy_id, payload_json, priority_score, now, now))
                inserted += 1
        return inserted

    def backfill_missing_descriptions(self, vacancies: list[dict[str, Any]]) -> int:
        """Add existing active vacancies without descriptions to the persistent queue.

        This is an idempotent migration helper: it does not fetch descriptions or
        alter vacancy scores/statuses. Existing queue attempts and loaded states
        are preserved by enqueue_candidates().
        """
        candidates: list[dict[str, Any]] = []
        for vacancy in vacancies:
            vacancy_id = str(vacancy.get("vacancy_id") or "").strip()
            if not vacancy_id:
                continue
            status = self._normalize_status(vacancy.get("status"))
            if status != "new":
                continue
            if str(vacancy.get("raw_text") or "").strip():
                continue
            try:
                if int(vacancy.get("details_loaded") or 0) == 1:
                    continue
            except (TypeError, ValueError):
                pass
            candidate = dict(vacancy)
            candidate["_queue_score"] = float(
                candidate.get("total_score", candidate.get("score", 0.0)) or 0.0
            )
            candidates.append(candidate)
        return self.enqueue_candidates(candidates)

    def get_pending_queue(self, limit: int | None = None) -> list[dict[str, Any]]:
        query = "SELECT payload_json FROM vacancy_queue WHERE status = 'pending' ORDER BY priority_score DESC, first_seen_at ASC, vacancy_id ASC"
        params: tuple[Any, ...] = ()
        if limit is not None and int(limit) > 0:
            query += " LIMIT ?"
            params = (int(limit),)
        with self._connection() as conn:
            rows = conn.execute(query, params).fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            try:
                payload = json.loads(str(row["payload_json"]))
            except (TypeError, json.JSONDecodeError):
                continue
            if isinstance(payload, dict):
                result.append(payload)
        return result

    def mark_queue_loaded(self, vacancy_id: str) -> None:
        now = self._now_iso()
        with self._connection() as conn:
            conn.execute("""UPDATE vacancy_queue SET status = 'loaded', attempts = attempts + 1,
                last_attempt_at = ?, loaded_at = ?, last_error = '' WHERE vacancy_id = ?""",
                (now, now, str(vacancy_id)))

    def mark_queue_failed(self, vacancy_id: str, error: str) -> None:
        now = self._now_iso()
        with self._connection() as conn:
            conn.execute("""UPDATE vacancy_queue SET status = 'pending', attempts = attempts + 1,
                last_attempt_at = ?, last_error = ? WHERE vacancy_id = ?""",
                (now, str(error or "")[:1000], str(vacancy_id)))

    def get_queue_stats(self) -> dict[str, int]:
        with self._connection() as conn:
            rows = conn.execute("SELECT status, COUNT(*) AS count FROM vacancy_queue GROUP BY status").fetchall()
        stats = {"pending": 0, "loaded": 0}
        for row in rows:
            stats[str(row["status"])] = int(row["count"])
        return stats

    def get_queue_items(self) -> list[dict[str, Any]]:
        """Return queue metadata together with the original vacancy card fields."""
        with self._connection() as conn:
            rows = conn.execute(
                """
                SELECT vacancy_id, payload_json, priority_score, status, attempts,
                       first_seen_at, last_seen_at, last_attempt_at, loaded_at, last_error
                FROM vacancy_queue
                ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END,
                         priority_score DESC, first_seen_at ASC, vacancy_id ASC
                """
            ).fetchall()
        items: list[dict[str, Any]] = []
        for row in rows:
            try:
                payload = json.loads(str(row["payload_json"]))
            except (TypeError, json.JSONDecodeError):
                payload = {}
            if not isinstance(payload, dict):
                payload = {}
            items.append({
                **payload,
                "vacancy_id": str(row["vacancy_id"]),
                "priority_score": float(row["priority_score"] or 0.0),
                "queue_status": str(row["status"] or ""),
                "attempts": int(row["attempts"] or 0),
                "first_seen_at": str(row["first_seen_at"] or ""),
                "last_seen_at": str(row["last_seen_at"] or ""),
                "last_attempt_at": str(row["last_attempt_at"] or ""),
                "loaded_at": str(row["loaded_at"] or ""),
                "last_error": str(row["last_error"] or ""),
            })
        return items
