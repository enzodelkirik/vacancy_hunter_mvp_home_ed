"""Offline integration tests for persistence and report generation."""
import tempfile
import unittest
from pathlib import Path

from config import Settings
from database import VacancyDatabase
from openpyxl import load_workbook
from report import ReportGenerator


class PersistenceAndReportTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)
        self.settings = Settings.load(self.root / "missing-config.json")
        self.db = VacancyDatabase(str(self.root / "test.db"))
        self.vacancy = {
            "vacancy_id": "987654321",
            "title": "Руководитель спортивных проектов",
            "company": "Тестовая спортивная организация",
            "salary": "от 250 000 ₽ на руки",
            "salary_from": 250000,
            "salary_to": None,
            "salary_currency": "₽",
            "salary_gross": False,
            "area": "Москва",
            "experience": "От 3 до 6 лет",
            "employment": "Полная занятость",
            "schedule": "Полный день",
            "published_at": "2026-12-22",
            "url": "https://hh.ru/vacancy/987654321",
            "source_queries": ["спортивные проекты"],
            "raw_text": "Управление спортивными проектами и координация подрядчиков.",
            "total_score": 84.5,
            "priority": "high",
            "recommended_resume": "Резюме 1",
            "recommended_resume_title": "Руководитель спортивных проектов",
            "profile_scores": {"P1": 84.5},
            "matched_keywords": "спорт; проекты; координация",
            "scoring_version": "test",
        }

    def test_upsert_persists_and_updates_without_duplicate_rows(self):
        self.db.upsert_vacancy(self.vacancy)
        first = self.db.get_all_vacancies()
        self.assertEqual(len(first), 1)
        self.assertEqual(first[0]["vacancy_id"], "987654321")
        self.assertEqual(first[0]["salary_from"], 250000)

        updated = {**self.vacancy, "total_score": 88.0, "raw_text": ""}
        self.db.upsert_vacancy(updated)
        rows = self.db.get_all_vacancies()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["total_score"], 88.0)
        self.assertTrue(rows[0]["raw_text"])

    def test_review_status_survives_later_search_upsert(self):
        self.db.upsert_vacancy(self.vacancy)
        self.db.set_status("987654321", "applied")
        self.db.upsert_vacancy({**self.vacancy, "total_score": 90.0})

        rows = self.db.get_all_vacancies()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "applied")
        self.assertIn(
            "тестовая спортивная организация||руководитель спортивных проектов",
            self.db.get_reviewed_company_title_map(),
        )

    def test_excel_and_markdown_reports_are_created_with_vacancy(self):
        self.db.upsert_vacancy(self.vacancy)
        self.db.enqueue_candidates([{**self.vacancy, "_queue_score": 73.5}])
        vacancies = self.db.get_all_vacancies()
        reporter = ReportGenerator(self.settings)
        excel_path = reporter.export_excel(
            vacancies,
            self.root / "result.xlsx",
            queue_items=self.db.get_queue_items(),
            application_drafts={
                "987654321": {
                    "letter": "Тестовый черновик сопроводительного письма.",
                    "used_fact_ids": ["SPORT_001"],
                    "warnings": ["Проверь числовые формулировки."],
                    "status": "Требует проверки",
                }
            },
        )
        markdown_path = reporter.export_markdown(vacancies, self.root / "result.md")

        self.assertTrue(excel_path.is_file())
        self.assertGreater(excel_path.stat().st_size, 0)
        workbook = load_workbook(excel_path)
        self.addCleanup(workbook.close)
        self.assertEqual(
            workbook.sheetnames,
            [
                "Сводка", "Высокий приоритет", "Стоит посмотреть", "Нужна проверка",
                "Низкая вероятность", "Все вакансии", "По профилям", "Обработанные",
                "Очередь загрузки", "История запусков", "Контроль качества", "Подготовка отклика",
            ],
        )
        sheet = workbook["Высокий приоритет"]
        values = list(sheet.values)
        self.assertGreaterEqual(len(values), 2)
        self.assertIn("Руководитель спортивных проектов", values[1])
        self.assertEqual(sheet["D2"].hyperlink.target, "https://hh.ru/vacancy/987654321")
        self.assertEqual(sheet["AA2"].hyperlink.target, "https://hh.ru/vacancy/987654321")
        all_sheet = workbook["Все вакансии"]
        all_headers = [cell.value for cell in all_sheet[1]]
        self.assertIn("Фикс. от", all_headers)
        self.assertIn("P5: Операционка", all_headers)
        self.assertEqual(all_sheet["G2"].value, 250000)
        for dimension_header in (
            "Проф. соответствие", "Отраслевая близость", "Критические требования",
            "Финансы", "Орг. условия", "Полнота информации",
        ):
            self.assertIn(dimension_header, all_headers)

        queue_sheet = workbook["Очередь загрузки"]
        self.assertEqual(queue_sheet.max_row, 2)
        self.assertEqual(queue_sheet["C2"].value, "Руководитель спортивных проектов")
        self.assertEqual(queue_sheet["H2"].value, 0)
        self.assertEqual(queue_sheet["N2"].hyperlink.target, "https://hh.ru/vacancy/987654321")
        history_sheet = workbook["История запусков"]
        self.assertEqual(history_sheet["A1"].value, "Дата / время")

        application_sheet = workbook["Подготовка отклика"]
        application_headers = [cell.value for cell in application_sheet[1]]
        self.assertIn("Основное резюме", application_headers)
        self.assertIn("Подходящие факты из реестра", application_headers)
        self.assertIn("Требует внимания", application_headers)
        self.assertIn("Черновик сопроводительного", application_headers)
        self.assertIn("Использованные факты", application_headers)
        self.assertIn("Предупреждения проверки", application_headers)
        self.assertIn("Статус черновика", application_headers)
        self.assertGreaterEqual(application_sheet.max_row, 2)
        self.assertIn("Резюме №1", str(application_sheet["E2"].value))
        self.assertEqual(application_sheet["L2"].value, "Тестовый черновик сопроводительного письма.")
        self.assertEqual(application_sheet["M2"].value, "SPORT_001")
        self.assertIn("Проверь числовые формулировки.", application_sheet["N2"].value)
        self.assertEqual(application_sheet["O2"].value, "Требует проверки")
        self.assertEqual(application_sheet["B2"].hyperlink.target, "https://hh.ru/vacancy/987654321")
        self.assertEqual(application_sheet["D2"].hyperlink.target, "https://hh.ru/vacancy/987654321")

        self.assertTrue(markdown_path.is_file())
        markdown = markdown_path.read_text(encoding="utf-8")
        self.assertIn("Руководитель спортивных проектов", markdown)
        self.assertIn("987654321", markdown)


if __name__ == "__main__":
    unittest.main()
