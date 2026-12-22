"""Regression tests for safe handling of complete HH search outages."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import main as app
from config import Settings
from main import run_search


class SearchFailureGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)
        self.settings = Settings.load(self.root / "missing-config.json")
        self.settings.paths.db_path = str(self.root / "vacancies.db")

    @patch("main.ReportGenerator")
    @patch("main.VacancyScorer")
    @patch("main.HHSearcher")
    @patch("main.VacancyDatabase")
    def test_all_queries_failed_preserves_database_and_reports(
        self, db_class, searcher_class, scorer_class, reporter_class
    ):
        db = db_class.return_value
        db.get_existing_ids_with_details.return_value = {"already-loaded"}

        searcher = searcher_class.return_value
        searcher.search_all_with_stats.return_value = (
            [],
            {
                "query_count": 4,
                "failed_query_count": 4,
                "failed_queries": [
                    {"query": "спорт", "error": "HTTP 503"},
                    {"query": "проекты", "error": "HTTP 503"},
                    {"query": "партнёрства", "error": "timeout"},
                    {"query": "безопасность", "error": "HTTP 429"},
                ],
            },
        )

        result = run_search(self.settings, self.root / "search.log")

        self.assertFalse(result)
        db.get_existing_ids_with_details.assert_called_once_with()
        db.upsert_vacancy.assert_not_called()
        db.get_all_vacancies.assert_not_called()
        scorer_class.return_value.score.assert_not_called()
        reporter_class.return_value.export_excel.assert_not_called()
        reporter_class.return_value.export_markdown.assert_not_called()

    @patch("main.ReportGenerator")
    @patch("main.VacancyScorer")
    @patch("main.HHSearcher")
    @patch("main.VacancyDatabase")
    def test_partial_query_failure_does_not_block_normal_report(
        self, db_class, searcher_class, scorer_class, reporter_class
    ):
        db = db_class.return_value
        db.get_existing_ids_with_details.return_value = set()
        db.get_all_vacancies.return_value = []

        searcher_class.return_value.search_all_with_stats.return_value = (
            [],
            {
                "query_count": 4,
                "failed_query_count": 1,
                "failed_queries": [{"query": "спорт", "error": "HTTP 503"}],
                "loaded_count": 0,
                "load_elapsed": 0.0,
            },
        )

        result = run_search(self.settings, self.root / "search.log")

        self.assertTrue(result)
        db.get_all_vacancies.assert_called_once_with()
        reporter_class.return_value.export_excel.assert_called_once_with([])
        reporter_class.return_value.export_markdown.assert_called_once_with([])

    def test_cli_returns_nonzero_exit_code_after_complete_search_failure(self):
        with (
            patch("sys.argv", ["vacancy-hunter", "search"]),
            patch.object(app, "setup_logging", return_value=self.root / "search.log"),
            patch.object(app.Settings, "load", return_value=self.settings),
            patch.object(app, "run_search", return_value=False),
        ):
            with self.assertRaises(SystemExit) as exc:
                app.main()

        self.assertEqual(exc.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
