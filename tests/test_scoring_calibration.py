"""Regression tests for Vacancy Hunter scoring calibration.

Run from the repository root:
    python -m unittest discover -s tests -v
"""
import re
import unittest

from config import Settings
from scoring import _ANTIMAGNET_RE


class ScoringCalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = Settings.load("config.json")

    def test_tender_and_procurement_are_not_global_antimagnet(self):
        for phrase in (
            "защита тендерной презентации",
            "участие в закупочных процедурах",
            "работа по 44-ФЗ и 223-ФЗ",
            "спонсорство и фандрайзинг спортивных мероприятий",
        ):
            with self.subTest(phrase=phrase):
                self.assertIsNone(_ANTIMAGNET_RE.search(phrase))

    def test_cold_calls_remain_antimagnet(self):
        self.assertIsNotNone(_ANTIMAGNET_RE.search("холодные звонки"))

    def test_tender_department_titles_are_penalized(self):
        patterns = [
            re.compile(pattern, re.IGNORECASE)
            for pattern, _ in self.config.global_title_penalties
        ]
        tender_patterns = [
            pattern for pattern, _ in self.config.global_title_penalties
            if "тендер" in pattern
        ]
        self.assertTrue(tender_patterns)
        compiled = [re.compile(pattern, re.IGNORECASE) for pattern in tender_patterns]
        for title in (
            "Начальник отдела тендеров",
            "Руководитель тендерного отдела",
            "Директор департамента тендеров",
            "Специалист по тендерам",
        ):
            with self.subTest(title=title):
                self.assertTrue(any(p.search(title) for p in compiled))

    def test_unrelated_titles_are_not_penalized_as_tender_roles(self):
        tender_patterns = [
            re.compile(pattern, re.IGNORECASE)
            for pattern, _ in self.config.global_title_penalties
            if "тендер" in pattern
        ]
        for title in (
            "Начальник отдела закупок",
            "Руководитель отдела продаж",
            "Менеджер по развитию партнёрств",
            "Специалист по подготовке тендерной документации",
        ):
            with self.subTest(title=title):
                self.assertFalse(any(p.search(title) for p in tender_patterns))

    def test_profile_four_does_not_penalize_starting_from_zero_by_itself(self):
        negatives = [
            re.compile(pattern, re.IGNORECASE)
            for pattern, _ in self.config.profiles[4].get("negative", [])
        ]
        self.assertFalse(any(p.search("запуск нового направления с нуля") for p in negatives))
        self.assertTrue(any(p.search("холодные звонки") for p in negatives))

    def test_global_body_penalties_do_not_include_procurement_or_fundraising(self):
        body_patterns = [
            re.compile(pattern, re.IGNORECASE)
            for pattern, _ in self.config.global_body_penalties
        ]
        for phrase in (
            "закупки оборудования",
            "работа по 223-ФЗ",
            "фандрайзинг спортивного турнира",
            "поиск новых спонсоров для клуба",
        ):
            with self.subTest(phrase=phrase):
                self.assertFalse(any(p.search(phrase) for p in body_patterns))


if __name__ == "__main__":
    unittest.main()
