"""Regression tests for Vacancy Hunter scoring calibration.

Run from the repository root:
    python -m unittest discover -s tests -v
"""
import re
import unittest

from config import Settings
from scoring import _ANTIMAGNET_RE, score_vacancy


class ScoringCalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = Settings.load("config.json")

    def score(self, title, description):
        return score_vacancy(
            {"title": title, "description": description, "city": "Москва"},
            self.config,
        )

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
        tender_patterns = [
            re.compile(pattern, re.IGNORECASE)
            for pattern, _ in self.config.global_title_penalties
            if "тендер" in pattern
        ]
        self.assertTrue(tender_patterns)
        for title in (
            "Начальник отдела тендеров",
            "Руководитель тендерного отдела",
            "Директор департамента тендеров",
            "Специалист по тендерам",
        ):
            with self.subTest(title=title):
                self.assertTrue(any(p.search(title) for p in tender_patterns))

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

    def test_corporate_events_without_sport_do_not_receive_sport_priority_bonus(self):
        result = self.score(
            "Event Manager",
            "Организация корпоративных мероприятий для сотрудников и клиентов. "
            "Работа с площадками, подрядчиками, бюджетами и сроками.",
        )
        self.assertNotIn("спорт/мероприятия приоритет №1", result["reasons"])

    def test_sports_tournaments_receive_sport_priority_bonus(self):
        result = self.score(
            "Руководитель спортивных проектов",
            "Организация спортивных турниров и соревнований, взаимодействие "
            "с федерациями и клубами, координация подрядчиков.",
        )
        self.assertIn("подтверждён спортивный домен и профильная функция", result["reasons"])

    def test_generic_sports_mention_in_employer_or_event_text_is_not_a_sports_anchor(self):
        result = self.score(
            "Event Project Manager — A&A Sports",
            "Спортивное маркетинговое агентство, event-проекты, партнёры и клиенты.",
        )
        self.assertNotIn("подтверждён спортивный домен и профильная функция", result["reasons"])
        self.assertEqual(result["profile_scores"]["P1"], 0.0)

    def test_sports_nutrition_is_not_sports_project_experience(self):
        result = self.score(
            "Операционный директор",
            "FMCG, спортивное питание, P&L, логистика и операционное управление.",
        )
        self.assertNotIn("подтверждён спортивный домен и профильная функция", result["reasons"])
        self.assertEqual(result["profile_scores"]["P1"], 0.0)

    def test_sports_competition_and_federation_are_valid_sports_anchors(self):
        result = self.score(
            "Руководитель спортивных проектов",
            "Подготовка турниров и соревнований, работа с федерациями и клубами.",
        )
        self.assertGreater(result["profile_scores"]["P1"], 0.0)
        self.assertIn("подтверждён спортивный домен и профильная функция", result["reasons"])

    def test_running_events_are_recognized_as_sports_projects(self):
        result = self.score(
            "Руководитель проектов (беговые события)",
            "Организация забегов и марафонов, координация подрядчиков и площадок.",
        )
        self.assertGreater(result["profile_scores"]["P1"], 0.0)
        self.assertIn("подтверждён спортивный домен и профильная функция", result["reasons"])

    def test_sports_direction_role_is_recognized_as_p1_domain(self):
        result = self.score(
            "Руководитель спортивного направления",
            "Развитие спортивного направления, организация соревнований и работа с клубами.",
        )
        self.assertGreater(result["profile_scores"]["P1"], 0.0)

    def test_sports_federation_project_role_is_recognized_as_p1_domain(self):
        result = self.score(
            "Менеджер проектов спортивной федерации",
            "Подготовка календарного плана, организация соревнований, взаимодействие с клубами.",
        )
        self.assertGreater(result["profile_scores"]["P1"], 0.0)

    def test_sports_federation_press_service_is_not_a_p1_project_role(self):
        result = self.score(
            "Руководитель пресс-службы в Федерации настольного тенниса России",
            "Работа со СМИ, подготовка пресс-релизов и информационное сопровождение.",
        )
        self.assertEqual(result["profile_scores"]["P1"], 0.0)

    def test_sports_entertainment_center_can_match_p2_venue_domain(self):
        result = self.score(
            "Операционный управляющий спортивно-развлекательного центра",
            "Управление работой спортивно-развлекательного центра, подрядчиками и инфраструктурой.",
        )
        self.assertGreater(result["profile_scores"]["P2"], 0.0)

    def test_p3_security_vacancy_with_unverified_core_requirements_is_capped(self):
        result = self.score(
            "Начальник отдела режима и безопасности",
            "Высшее юридическое образование, допуск к государственной тайне, "
            "антитеррористическая защищённость, паспорт безопасности объекта, "
            "служебные расследования и пропускной режим.",
        )
        self.assertLessEqual(result["profile_scores"]["P3"], 48.0)
        self.assertIn("критические требования P3 без подтверждённого опыта", result["reasons"])

    def test_vacancy_keywords_are_not_returned_as_candidate_skills(self):
        result = self.score(
            "Специалист по экономической безопасности",
            "Проверка контрагентов, due diligence, служебные проверки, оценка рисков.",
        )
        self.assertEqual(result["skill_match_pct"], 0)
        self.assertEqual(result["matched_skills"], [])
        self.assertIn("не оцениваются по словам из вакансии", result["skill_match_summary"])

    def test_no_domain_match_does_not_default_to_resume_one(self):
        result = self.score(
            "Специалист",
            "Выполнение поручений и работа с информацией.",
        )
        self.assertIsNone(result["best_profile_id"])
        self.assertEqual(result["best_profile_name"], "Нет подходящего профиля")

    def test_strict_english_is_marked_as_language_risk_not_sanctions_compliance(self):
        result = self.score(
            "Менеджер международных проектов",
            "Требуется свободное владение английским языком. "
            "Работа с международными партнёрами и проектной командой.",
        )
        self.assertIn("языковой риск", result["reasons"].lower())
        self.assertNotIn("санкционный комплаенс", result["reasons"].lower())

    def test_sanctions_compliance_remains_a_separate_professional_requirement(self):
        result = self.score(
            "Специалист по комплаенсу",
            "Опыт санкционного комплаенса, проверка по OFAC и оценка рисков.",
        )
        self.assertIn("санкционный комплаенс", result["reasons"].lower())
        self.assertNotIn("языковой риск", result["reasons"].lower())

    def test_all_five_profile_scores_are_preserved(self):
        result = self.score(
            "Руководитель проектов",
            "Координация проектов, подрядчиков и подразделений, регламенты, "
            "переговоры с партнёрами, аналитика и отчётность.",
        )
        for code in ("P1", "P2", "P3", "P4", "P5"):
            with self.subTest(profile=code):
                self.assertIn(code, result["profile_scores"])

    def test_moscow_salary_below_target_gets_moderate_penalty(self):
        result = score_vacancy(
            {
                "title": "Руководитель проектов",
                "description": "Управление проектами и координация подрядчиков.",
                "city": "Москва",
                "salary_from": 180000,
                "salary_currency": "RUB",
                "salary_gross": False,
            },
            self.config,
        )
        self.assertIn("з/п ниже порога Москва/МО", result["reasons"])
        self.assertNotIn("существенно ниже порога", result["reasons"])

    def test_very_low_moscow_salary_gets_additional_penalty(self):
        result = score_vacancy(
            {
                "title": "Руководитель проектов",
                "description": "Управление проектами и координация подрядчиков.",
                "city": "Москва",
                "salary_from": 120000,
                "salary_currency": "RUB",
                "salary_gross": False,
            },
            self.config,
        )
        self.assertIn("з/п существенно ниже порога Москва/МО", result["reasons"])

    def test_missing_salary_is_not_excluded_and_receives_small_penalty(self):
        result = self.score(
            "Руководитель спортивных проектов",
            "Организация спортивных турниров, работа с федерациями и подрядчиками.",
        )
        self.assertIn("[з/п не указана] (-7)", result["reasons"])
        self.assertIn("P1", result["profile_scores"])

    def test_salary_range_is_evaluated_by_guaranteed_lower_bound(self):
        result = score_vacancy(
            {
                "title": "Руководитель проектов",
                "description": "Управление проектами и координация подрядчиков.",
                "city": "Москва",
                "salary_from": 150000,
                "salary_to": 250000,
                "salary_currency": "RUB",
                "salary_gross": False,
            },
            self.config,
        )
        self.assertIn("з/п ниже порога Москва/МО", result["reasons"])
        self.assertNotIn("з/п проходит порог Москва/МО", result["reasons"])

    def test_regions_salary_uses_separate_higher_threshold(self):
        result = score_vacancy(
            {
                "title": "Руководитель проектов",
                "description": "Управление проектами и координация подрядчиков.",
                "city": "Казань",
                "salary_from": 300000,
                "salary_currency": "RUB",
                "salary_gross": False,
            },
            self.config,
        )
        self.assertIn("з/п ниже порога Регионы РФ", result["reasons"])


    def test_gross_salary_is_normalized_before_threshold_check(self):
        result = score_vacancy(
            {
                "title": "Руководитель проектов",
                "description": "Управление проектами и координация подрядчиков.",
                "city": "Москва",
                "salary_from": 230000,
                "salary_to": 300000,
                "salary_currency": "RUB",
                "salary_gross": True,
            },
            self.config,
        )
        # 230 000 gross -> approximately 200 100 net at the current 13% model.
        self.assertIn("з/п проходит порог Москва/МО", result["reasons"])
        self.assertNotIn("з/п ниже порога Москва/МО", result["reasons"])

    def test_upper_bound_is_used_only_when_lower_bound_is_missing(self):
        result = score_vacancy(
            {
                "title": "Руководитель проектов",
                "description": "Управление проектами и координация подрядчиков.",
                "city": "Москва",
                "salary_to": 210000,
                "salary_currency": "RUB",
                "salary_gross": False,
            },
            self.config,
        )
        self.assertIn("з/п проходит порог Москва/МО", result["reasons"])
        self.assertNotIn("[з/п не указана]", result["reasons"])


if __name__ == "__main__":
    unittest.main()


class ProfileRelevanceGuardrailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = Settings.load("config.json")

    def test_residential_complex_manager_cannot_become_high_priority_from_generic_words(self):
        result = score_vacancy(
            {
                "title": "Управляющий жилым комплексом бизнес-класса",
                "description": (
                    "Управление объектом недвижимости, координация подрядчиков, "
                    "контроль процессов, регламентов и качества сервиса."
                ),
                "city": "Москва",
            },
            self.config,
        )
        self.assertLessEqual(result["best_score"], 48.0)
        self.assertIn("профиль жилой недвижимости", result["reasons"])

    def test_sports_project_lead_keeps_profile_one_as_a_strong_match(self):
        result = score_vacancy(
            {
                "title": "Руководитель спортивных проектов",
                "description": (
                    "Организация спортивных турниров и соревнований, "
                    "взаимодействие с федерациями, клубами и подрядчиками."
                ),
                "city": "Москва",
                "salary_from": 250000,
                "salary_currency": "RUB",
                "salary_gross": False,
            },
            self.config,
        )
        self.assertGreater(result["profile_scores"]["P1"], 48.0)
        self.assertIn("P1", result["profile_scores"])

    def test_generic_project_manager_is_not_discarded_but_requires_domain_anchor(self):
        result = score_vacancy(
            {
                "title": "Руководитель проектов",
                "description": (
                    "Управление проектами, координация подрядчиков и подразделений, "
                    "внедрение регламентов и контроль сроков."
                ),
                "city": "Москва",
            },
            self.config,
        )
        self.assertLessEqual(result["profile_scores"]["P1"], 40.0)
        self.assertGreater(result["profile_scores"]["P5"], result["profile_scores"]["P1"])
        self.assertEqual(result["best_profile_id"], 5)
        self.assertGreater(result["profile_scores"]["P5"], 0.0)
        self.assertLessEqual(result["profile_scores"]["P1"], 48.0)


