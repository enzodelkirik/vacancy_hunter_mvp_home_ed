import unittest

from config import Settings
from scoring import score_vacancy, _load_fact_registry
from application_assistant.selector import select_candidate_profile


class MultidimensionalScoringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = Settings.load("config.json")

    def score(self, title, description, **extra):
        return score_vacancy(
            {"title": title, "description": description, "city": "Москва", **extra},
            self.config,
        )

    def test_result_contains_six_independent_dimensions(self):
        result = self.score(
            "Руководитель спортивных проектов",
            "Организация спортивных турниров, работа с федерациями и подрядчиками.",
            salary_from=240000, salary_currency="RUB", salary_gross=False,
            employment="Полная занятость",
        )
        self.assertEqual(set(result["dimension_scores"]), {
            "professional_fit", "industry_affinity", "critical_requirements",
            "finance", "organizational_conditions", "information_completeness",
        })

    def test_professional_fit_uses_confirmed_candidate_facts(self):
        result = self.score(
            "Руководитель спортивных проектов",
            "Организация спортивных турниров, работа с федерациями и подрядчиками.",
        )
        self.assertGreater(result["dimension_scores"]["professional_fit"], 48)
        self.assertTrue(result["candidate_evidence_ids"])
        self.assertGreater(result["profile_scores"]["P1"], 48)
        self.assertEqual(result["best_profile_id"], 1)

    def test_sports_venue_primary_profile_wins_over_generic_cross_profile_facts(self):
        result = self.score(
            "Руководитель спортивного объекта",
            (
                "Управление спортивным объектом и спортивным комплексом, "
                "эксплуатация площадок, аренда, договоры и координация подрядчиков."
            ),
        )
        selection = select_candidate_profile(
            {
                "title": "Руководитель спортивного объекта",
                "description": (
                    "Управление спортивным объектом и спортивным комплексом, "
                    "эксплуатация площадок, аренда, договоры и координация подрядчиков."
                ),
            },
            _load_fact_registry(str(self.config.paths.get("candidate_facts_path", "data/candidate_facts.json"))),
            max_facts=100,
        )
        self.assertEqual(selection["primary_profile"], "P2", msg=str(selection))
        self.assertGreater(result["profile_scores"]["P2"], 0)
        self.assertEqual(result["best_profile_id"], 2)

    def test_generic_project_risk_language_does_not_create_security_profile_evidence(self):
        result = self.score(
            "Заместитель начальника управления",
            (
                "Координация подразделений, управление проектами, проверка "
                "исполнения задач, оценка рисков сроков и контроль регламентов."
            ),
        )
        self.assertEqual(result["best_profile_id"], 5)
        self.assertEqual(result["profile_scores"]["P3"], 0)
        self.assertGreater(result["profile_scores"]["P5"], 0)

    def test_generic_dzo_and_contract_facts_do_not_inflate_security_evidence(self):
        result = self.score(
            "Директор службы безопасности",
            (
                "Координация дочерних обществ, инвентаризация, реорганизация, "
                "сбор информации, согласование договоров и замечания контрагентов."
            ),
        )
        self.assertEqual(result["profile_scores"]["P3"], 0)
        self.assertGreater(result["profile_scores"]["P5"], 0)
        self.assertEqual(result["best_profile_id"], 5)

    def test_explicit_counterparty_screening_keeps_security_evidence(self):
        result = self.score(
            "Руководитель направления проверки контрагентов",
            (
                "Проверка контрагентов, due diligence, оценка благонадёжности "
                "и аффилированности."
            ),
        )
        self.assertGreater(result["profile_scores"]["P3"], 0)
        self.assertEqual(result["best_profile_id"], 3)

    def test_aml_keyword_does_not_create_candidate_experience(self):
        result = self.score(
            "Специалист по комплаенсу",
            "Обязателен опыт AML/KYC и санкционного комплаенса, проверка по OFAC.",
        )
        self.assertEqual(result["profile_scores"]["P3"], 0)
        self.assertEqual(result["critical_requirements"][0]["status"], "unknown")
        self.assertTrue(result["critical_warnings"])

    def test_unknown_aml_requirement_blocks_high_priority_despite_strong_general_match(self):
        result = self.score(
            "Руководитель направления проверки контрагентов",
            (
                "Проверка контрагентов, due diligence, оценка рисков и подготовка "
                "аналитических заключений. Работа с дочерними обществами и группой компаний, "
                "взаимодействие с ФСБ и государственными структурами, согласование документов "
                "и допусков, аудит и проверочные мероприятия, инвентаризация, реорганизация "
                "и оптимизация процессов, координация исполнителей, переговоры и договоры. "
                "Обязателен практический опыт AML/KYC."
            ),
            salary_from=250000, salary_currency="RUB", salary_gross=False,
            employment="Полная занятость", experience="От 3 до 6 лет",
        )
        self.assertEqual(result["critical_requirements"][0]["status"], "unknown")
        self.assertTrue(result["priority_gate_applied"])
        self.assertGreaterEqual(result["uncapped_total_score"], 72.0)
        self.assertLess(result["total_score"], 72.0)
        self.assertNotEqual(result["priority"], "high")
        self.assertTrue(any("Высокий приоритет ограничен" in x for x in result["critical_warnings"]))

    def test_missing_description_is_not_treated_as_unknown_specialist_qualification(self):
        result = self.score(
            "Руководитель проектов",
            "",
            salary_from=250000, salary_currency="RUB", salary_gross=False,
            employment="Полная занятость",
        )
        self.assertFalse(result["priority_gate_applied"])

    def test_unconfirmed_security_leadership_blocks_high_priority(self):
        result = self.score(
            "Директор службы безопасности",
            (
                "Проверка контрагентов, оценка рисков и служебные проверки. "
                "Работа с дочерними обществами и группой компаний, взаимодействие с ФСБ "
                "и государственными структурами, согласование документов и допусков, аудит "
                "и проверочные мероприятия, инвентаризация, реорганизация и оптимизация "
                "процессов, координация исполнителей, переговоры и договоры. "
                "Обязателен подтверждённый опыт руководства службой безопасности."
            ),
            salary_from=250000, salary_currency="RUB", salary_gross=False,
            employment="Полная занятость", experience="От 3 до 6 лет",
        )
        statuses = {item["code"]: item["status"] for item in result["critical_requirements"]}
        self.assertEqual(statuses["security_leadership"], "unknown")
        self.assertTrue(result["priority_gate_applied"])
        self.assertNotEqual(result["priority"], "high")

    def test_missing_salary_is_neutral_to_professional_fit(self):
        description = "Организация спортивных турниров, работа с федерациями и подрядчиками."
        without_salary = self.score("Руководитель спортивных проектов", description)
        with_salary = self.score(
            "Руководитель спортивных проектов", description,
            salary_from=240000, salary_currency="RUB", salary_gross=False,
        )
        self.assertEqual(
            without_salary["dimension_scores"]["professional_fit"],
            with_salary["dimension_scores"]["professional_fit"],
        )
        self.assertEqual(without_salary["dimension_scores"]["finance"], 50)

    def test_technical_degree_requirement_is_unknown_not_failed(self):
        result = self.score(
            "Руководитель инженерного отдела",
            "Обязательно высшее техническое образование и опыт работы в проектировании.",
        )
        statuses = {item["code"]: item["status"] for item in result["critical_requirements"]}
        self.assertEqual(statuses["engineering_education"], "unknown")
        self.assertGreaterEqual(result["dimension_scores"]["critical_requirements"], 50)

    def test_generic_corporate_events_do_not_create_sports_experience(self):
        result = self.score(
            "Event Manager",
            "Организация корпоративных мероприятий, работа с площадками и подрядчиками.",
        )
        self.assertEqual(result["profile_scores"]["P1"], 0)

    def test_version_and_regional_threshold_are_aligned(self):
        self.assertEqual(self.config.scoring_version, "mvp-v0.1-evidence")
        self.assertEqual(self.config.search.min_salary_regions_rf, 350000)
        self.assertEqual(self.config.search.max_cards_per_run, 300)


if __name__ == "__main__":
    unittest.main()
