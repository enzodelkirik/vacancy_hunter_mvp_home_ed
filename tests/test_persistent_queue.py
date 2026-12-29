"""Regression tests for the persistent vacancy-detail queue and score storage."""
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from config import Settings
from database import VacancyDatabase
from hh_search import HHSearcher
from main import run_queue_load


def card(vacancy_id, title=None):
    return {
        "vacancy_id": str(vacancy_id),
        "title": title or f"Руководитель проектов {vacancy_id}",
        "company": "Тестовая компания",
        "area": "Москва",
        "url": f"https://hh.ru/vacancy/{vacancy_id}",
        "source_queries": ["тестовый запрос"],
        "raw_text": "",
    }


class PersistentQueueTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)
        self.db_path = self.root / "vacancies.db"
        self.db = VacancyDatabase(str(self.db_path))

    def test_backfill_adds_only_active_vacancies_without_descriptions_idempotently(self):
        self.db.upsert_vacancy({**card("701"), "total_score": 88})
        self.db.upsert_vacancy({**card("702"), "total_score": 20, "raw_text": "Уже загружено"})
        self.db.upsert_vacancy({**card("703"), "total_score": 70, "status": "applied"})
        self.db.upsert_vacancy({**card("704"), "total_score": 65, "details_loaded": 1})

        vacancies = self.db.get_all_vacancies(include_handled=True)
        self.assertEqual(self.db.backfill_missing_descriptions(vacancies), 1)
        self.assertEqual(self.db.backfill_missing_descriptions(vacancies), 1)

        pending = self.db.get_pending_queue()
        self.assertEqual([item["vacancy_id"] for item in pending], ["701"])
        self.assertEqual(self.db.get_queue_stats()["pending"], 1)
        saved = {item["vacancy_id"]: item for item in self.db.get_all_vacancies()}
        self.assertEqual(saved["701"]["total_score"], 88)
        self.assertEqual(saved["701"]["status"], "new")

    def test_queue_survives_reopen_and_retries_failed_candidates(self):
        self.db.enqueue_candidates([
            {**card("101"), "_queue_score": 15},
            {**card("102"), "_queue_score": 85},
        ])
        reopened = VacancyDatabase(str(self.db_path))
        pending = reopened.get_pending_queue()
        self.assertEqual([item["vacancy_id"] for item in pending], ["102", "101"])

        reopened.mark_queue_failed("102", "temporary network error")
        self.assertEqual(reopened.get_queue_stats()["pending"], 2)
        reopened.mark_queue_loaded("101")
        pending_after = reopened.get_pending_queue()
        self.assertEqual([item["vacancy_id"] for item in pending_after], ["102"])
        self.assertEqual(reopened.get_queue_stats()["loaded"], 1)

    def test_queue_upsert_does_not_reopen_a_loaded_candidate(self):
        self.db.enqueue_candidates([{**card("201"), "_queue_score": 50}])
        self.db.mark_queue_loaded("201")
        self.db.enqueue_candidates([{**card("201", "Обновлённое название"), "_queue_score": 90}])
        self.assertEqual(self.db.get_pending_queue(), [])
        self.assertEqual(self.db.get_queue_stats()["loaded"], 1)

    def test_six_dimensions_and_evidence_are_persisted(self):
        vacancy = {
            **card("301"),
            "salary": "от 250 000 ₽",
            "dimension_scores": {
                "professional_fit": 80,
                "industry_affinity": 90,
                "critical_requirements": 100,
                "finance": 100,
                "organizational_conditions": 75,
                "information_completeness": 90,
            },
            "critical_requirements": [{"code": "aml", "status": "unknown"}],
            "critical_warnings": ["Нужна ручная проверка"],
            "candidate_evidence_ids": ["SPORT_001"],
            "selected_candidate_facts": [{"id": "SPORT_001", "confidence": "confirmed"}],
        }
        self.db.upsert_vacancy(vacancy)
        saved = self.db.get_all_vacancies()[0]
        import json
        self.assertEqual(json.loads(saved["dimension_scores"])["professional_fit"], 80)
        self.assertEqual(json.loads(saved["critical_requirements"])[0]["status"], "unknown")
        self.assertEqual(json.loads(saved["critical_warnings"])[0], "Нужна ручная проверка")
        self.assertEqual(json.loads(saved["candidate_evidence_ids"]), ["SPORT_001"])
        self.assertEqual(json.loads(saved["selected_candidate_facts"])[0]["id"], "SPORT_001")

    def test_search_sorts_before_limit_and_persists_deferred_cards(self):
        settings = Settings.load(self.root / "missing-config.json")
        settings.search["max_cards_per_run"] = 1
        searcher = HHSearcher(settings)
        searcher.collect_queries = lambda: ["тест"]
        searcher.search_query = lambda query: [card("401"), card("402")]
        searcher._sleep = lambda: None
        searcher._load_vacancy_details = lambda item: {
            **item, "details_loaded": 1, "raw_text": "Полное описание вакансии"
        }
        discovered = []
        loaded, stats = searcher.search_all_with_stats(
            skip_ids=set(),
            on_discovered=lambda items: discovered.extend(items),
            ranker=lambda item: 90 if item["vacancy_id"] == "402" else 10,
        )
        self.assertEqual([item["vacancy_id"] for item in loaded], ["402"])
        self.assertEqual([item["vacancy_id"] for item in stats["deferred_vacancies"]], ["401"])
        self.assertEqual({item["vacancy_id"] for item in discovered}, {"401", "402"})
        self.db.enqueue_candidates(discovered)
        self.assertEqual([item["vacancy_id"] for item in self.db.get_pending_queue()], ["402", "401"])

    def test_pending_candidate_is_rehydrated_even_if_absent_from_new_search(self):
        settings = Settings.load(self.root / "missing-config.json")
        settings.search["max_cards_per_run"] = 1
        searcher = HHSearcher(settings)
        searcher.collect_queries = lambda: ["новый поиск"]
        searcher.search_query = lambda query: []
        searcher._sleep = lambda: None
        searcher._load_vacancy_details = lambda item: {
            **item, "details_loaded": 1, "raw_text": "Повторно загруженное описание"
        }
        queued = card("501")
        loaded, stats = searcher.search_all_with_stats(
            skip_ids=set(), queued_candidates=[queued], ranker=lambda item: 70
        )
        self.assertEqual([item["vacancy_id"] for item in loaded], ["501"])
        self.assertEqual(stats["queued_candidates_count"], 1)
        self.assertEqual(stats["deferred_count"], 0)

    def test_queue_load_processes_only_pending_queue_without_search(self):
        settings = Settings.load(self.root / "missing-config.json")
        settings.paths.db_path = str(self.db_path)
        settings.search["max_cards_per_run"] = 1

        first = card("801")
        second = card("802")
        self.db.upsert_vacancy(first)
        self.db.upsert_vacancy(second)
        self.db.enqueue_candidates([
            {**first, "_queue_score": 90},
            {**second, "_queue_score": 80},
        ])

        fake_searcher = unittest.mock.Mock()
        fake_searcher._load_vacancy_details.side_effect = lambda item: {
            **item, "details_loaded": 1, "raw_text": "Полное описание вакансии"
        }
        fake_scorer = unittest.mock.Mock()
        fake_scorer.score.return_value = {"total_score": 77, "dimension_scores": {}}

        with patch("main.HHSearcher", return_value=fake_searcher), patch(
            "main.VacancyScorer", return_value=fake_scorer
        ):
            run_queue_load(settings, self.root / "queue-load.log", "test-queue-load")

        self.assertEqual(fake_searcher._load_vacancy_details.call_count, 1)
        self.assertEqual(self.db.get_queue_stats()["loaded"], 1)
        self.assertEqual(self.db.get_queue_stats()["pending"], 1)
        saved = {item["vacancy_id"]: item for item in self.db.get_all_vacancies()}
        self.assertEqual(saved["801"]["raw_text"], "Полное описание вакансии")
        self.assertEqual(saved["801"]["total_score"], 77)

    def test_already_loaded_ids_are_not_reinserted_into_the_queue(self):
        settings = Settings.load(self.root / "missing-config.json")
        searcher = HHSearcher(settings)
        searcher.collect_queries = lambda: ["тест"]
        searcher.search_query = lambda query: [card("601"), card("602")]
        searcher._sleep = lambda: None
        discovered = []
        searcher.search_all_with_stats(
            skip_ids={"601"},
            on_discovered=lambda items: discovered.extend(items),
        )
        self.assertEqual([item["vacancy_id"] for item in discovered], ["602"])


if __name__ == "__main__":
    unittest.main()
