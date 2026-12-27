import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook

import main
from config import Settings
from database import VacancyDatabase
from application_assistant.ollama_client import OllamaError, OllamaTimeoutError


class DraftsCommandTests(unittest.TestCase):
    def test_drafts_command_creates_report_with_clear_warning_when_ollama_is_offline(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            settings = Settings.load(root / "missing-config.json")
            settings.paths.db_path = str(root / "data" / "test.db")
            settings.paths.excel_path = str(root / "output" / "vacancies.xlsx")
            settings.paths.report_path = str(root / "output" / "report.md")

            db = VacancyDatabase(settings.paths.db_path)
            db.upsert_vacancy(
                {
                    "vacancy_id": "987654321",
                    "title": "Руководитель спортивных проектов",
                    "company": "Тестовая спортивная организация",
                    "url": "https://hh.ru/vacancy/987654321",
                    "raw_text": (
                        "Управление спортивными проектами, подготовка спортивных мероприятий "
                        "и координация подрядчиков."
                    ),
                    "total_score": 90,
                    "priority": "high",
                    "status": "new",
                    "recommended_resume": "Резюме 1",
                }
            )

            class OfflineClient:
                def __init__(self, **kwargs):
                    pass

                def check_available(self):
                    raise OllamaError("Ollama is offline in this test.")

            with patch.object(main, "OllamaClient", OfflineClient):
                result = main.run_drafts(settings, root / "drafts.log", "test_run")

            self.assertTrue(result)
            report_dir = root / "output" / "runs"
            excel_files = list(report_dir.glob("VacancyHunter_test_run.xlsx"))
            self.assertEqual(len(excel_files), 1)

            workbook = load_workbook(excel_files[0])
            self.addCleanup(workbook.close)
            sheet = workbook["Подготовка отклика"]
            self.assertEqual(sheet["O2"].value, "Черновик не создан — Ollama недоступен")
            self.assertIn("Ollama is offline", sheet["N2"].value)
            self.assertIn(sheet["L2"].value, (None, ""))


    def test_drafts_command_stops_after_first_model_timeout_and_saves_report(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            settings = Settings.load(root / "missing-config.json")
            settings.paths.db_path = str(root / "data" / "test.db")
            settings.paths.excel_path = str(root / "output" / "vacancies.xlsx")
            settings.paths.report_path = str(root / "output" / "report.md")

            db = VacancyDatabase(settings.paths.db_path)
            for vacancy_id in ("111111111", "222222222"):
                db.upsert_vacancy(
                    {
                        "vacancy_id": vacancy_id,
                        "title": "Менеджер спортивных проектов",
                        "company": "Тестовая организация",
                        "url": f"https://hh.ru/vacancy/{vacancy_id}",
                        "raw_text": "Спортивные проекты и организация спортивных мероприятий.",
                        "total_score": 90,
                        "priority": "high",
                        "status": "new",
                        "recommended_resume": "Резюме 1",
                    }
                )

            class AvailableClient:
                def __init__(self, **kwargs):
                    pass

                def check_available(self):
                    return None

            selection = {
                "selected_facts": [
                    {
                        "id": "SPORT_001",
                        "text": "Участвовал в подготовке спортивных мероприятий.",
                        "confidence": "confirmed",
                    }
                ]
            }

            with (
                patch.object(main, "OllamaClient", AvailableClient),
                patch.object(main, "build_application_plans", return_value=[
                    {"vacancy_id": "111111111"},
                    {"vacancy_id": "222222222"},
                ]),
                patch.object(main, "select_candidate_profile", return_value=selection),
                patch.object(
                    main,
                    "generate_cover_letter",
                    side_effect=OllamaTimeoutError("model timed out"),
                ) as generate,
            ):
                result = main.run_drafts(settings, root / "drafts.log", "timeout_run")

            self.assertTrue(result)
            self.assertEqual(generate.call_count, 1)
            report_path = root / "output" / "runs" / "VacancyHunter_timeout_run.xlsx"
            workbook = load_workbook(report_path)
            self.addCleanup(workbook.close)
            sheet = workbook["Подготовка отклика"]
            self.assertEqual(sheet["O2"].value, "Ошибка генерации — тайм-аут модели")
            self.assertEqual(sheet["O3"].value, "Отложено — остановлено после тайм-аута модели")


if __name__ == "__main__":
    unittest.main()
