import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook

import main
from config import Settings
from database import VacancyDatabase
from application_assistant.ollama_client import OllamaError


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


if __name__ == "__main__":
    unittest.main()
