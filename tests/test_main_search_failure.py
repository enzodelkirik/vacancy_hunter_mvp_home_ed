"""Regression tests for safe handling of complete HH search outages and run archives."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import ANY, patch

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
        self.settings.paths.excel_path = str(self.root / "output" / "current.xlsx")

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

        result = run_search(self.settings, self.root / "search.log", "20261222_120000_000001")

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

        run_id = "20261222_120000_000002"
        result = run_search(self.settings, self.root / "search.log", run_id)

        self.assertTrue(result)
        db.get_all_vacancies.assert_called_once_with()
        expected_excel = self.root / "output" / "runs" / f"VacancyHunter_{run_id}.xlsx"
        expected_markdown = self.root / "output" / "runs" / f"VacancyHunter_{run_id}.md"
        reporter_class.return_value.export_excel.assert_called_once_with(
            [], expected_excel, queue_items=db_class.return_value.get_queue_items()
        )
        reporter_class.return_value.export_markdown.assert_called_once_with([], expected_markdown)

    @patch("main.ReportGenerator")
    @patch("main.VacancyScorer")
    @patch("main.VacancyDatabase")
    def test_report_command_exports_existing_scores_without_recalculation(
        self, db_class, scorer_class, reporter_class
    ):
        db = db_class.return_value
        db.get_all_vacancies.return_value = [
            {"vacancy_id": "123", "title": "Сохранённая вакансия", "total_score": 67.0}
        ]
        run_id = "20261229_130000_000001"

        app.run_report(self.settings, self.root / "report.log", run_id)

        expected_excel = self.root / "output" / "runs" / f"VacancyHunter_{run_id}.xlsx"
        expected_markdown = self.root / "output" / "runs" / f"VacancyHunter_{run_id}.md"
        reporter_class.return_value.export_excel.assert_called_once_with(
            db.get_all_vacancies.return_value,
            expected_excel,
            queue_items=db.get_queue_items.return_value,
        )
        reporter_class.return_value.export_markdown.assert_called_once_with(
            db.get_all_vacancies.return_value, expected_markdown
        )
        db.update_score.assert_not_called()
        db.upsert_vacancy.assert_not_called()
        scorer_class.assert_not_called()

    @patch("main.ReportGenerator")
    @patch("main.VacancyScorer")
    @patch("main.VacancyDatabase")
    def test_report_command_does_not_create_empty_report(
        self, db_class, scorer_class, reporter_class
    ):
        db_class.return_value.get_all_vacancies.return_value = []

        app.run_report(self.settings, self.root / "report.log", "20261229_130001_000002")

        reporter_class.return_value.export_excel.assert_not_called()
        reporter_class.return_value.export_markdown.assert_not_called()
        scorer_class.assert_not_called()

    def test_report_paths_are_unique_and_timestamped(self):
        first = app._report_paths(self.settings, "20261222_120000_000001")
        second = app._report_paths(self.settings, "20261222_120001_000002")

        self.assertNotEqual(first[0], second[0])
        self.assertNotEqual(first[1], second[1])
        self.assertEqual(first[0].name, "VacancyHunter_20261222_120000_000001.xlsx")
        self.assertEqual(first[1].name, "VacancyHunter_20261222_120000_000001.md")
        self.assertEqual(first[0].parent, self.root / "output" / "runs")

    def test_logging_creates_a_separate_file_for_each_run(self):
        log_dir = self.root / "logs"
        first = app.setup_logging(log_dir, "search", "20261222_120000_000001")
        logging = __import__("logging")
        logging.info("first run marker")
        for handler in logging.getLogger().handlers[:]:
            handler.flush()
            handler.close()
            logging.getLogger().removeHandler(handler)

        second = app.setup_logging(log_dir, "search", "20261222_120001_000002")
        logging.info("second run marker")
        for handler in logging.getLogger().handlers[:]:
            handler.flush()
            handler.close()
            logging.getLogger().removeHandler(handler)

        self.assertNotEqual(first, second)
        self.assertTrue(first.is_file())
        self.assertTrue(second.is_file())
        self.assertIn("first run marker", first.read_text(encoding="utf-8"))
        self.assertIn("second run marker", second.read_text(encoding="utf-8"))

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
