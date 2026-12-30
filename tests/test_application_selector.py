import unittest

from application_assistant.selector import _PROFILE_TO_RESUME, select_candidate_profile


def _registry():
    return {
        "facts": [
            {
                "id": "SPORT_001",
                "category": "масштаб мероприятий",
                "fact": "Около 100 спортивных мероприятий, преимущественно международных.",
                "safe_wording": "Участвовал в подготовке и проведении около 100 спортивных мероприятий.",
                "profiles": ["P1", "P2", "P5"],
                "confidence": "confirmed",
                "relevance_tags": ["sports_events", "event_scale"],
            },
            {
                "id": "SPORT_002",
                "category": "подготовка объектов",
                "fact": "Полный цикл подготовки спортивных объектов, координация подрядчиков.",
                "safe_wording": "Обеспечивал полный цикл операционной подготовки спортивных объектов и координировал подрядчиков.",
                "profiles": ["P1", "P2", "P5"],
                "confidence": "confirmed",
                "relevance_tags": ["sports_events", "sports_venues", "venue_preparation", "contractors"],
            },
            {
                "id": "SPORT_004",
                "category": "ключевой проект",
                "fact": "Подготовка всего комплекса «Лужники» к финалу Лиги чемпионов UEFA 2008.",
                "safe_wording": "Участвовал в операционной подготовке всего комплекса «Лужники» к финалу Лиги чемпионов UEFA 2008.",
                "profiles": ["P1", "P2"],
                "confidence": "confirmed",
                "relevance_tags": ["sports_events", "sports_venues", "major_event"],
            },
            {
                "id": "UDM_001",
                "category": "корпоративные клиенты",
                "fact": "Самостоятельно вёл направление корпоративных клиентов.",
                "safe_wording": "Самостоятельно вёл направление работы с корпоративными клиентами.",
                "profiles": ["P4", "P5"],
                "confidence": "confirmed",
                "relevance_tags": ["corporate_clients", "partnerships"],
            },
        ]
    }


class ApplicationSelectorTests(unittest.TestCase):
    def test_sports_event_role_prefers_resume_one_over_corporate_profile(self):
        result = select_candidate_profile(
            {
                "vacancy_id": "139293527",
                "title": "Менеджер корпоративных мероприятий",
                "description": (
                    "Организация корпоративных спортивных мероприятий, взаимодействие "
                    "с корпоративными клиентами и партнёрами, подрядчики, бюджеты, волонтёры и SMM."
                ),
            },
            _registry(),
        )

        self.assertEqual(result["primary_profile"], "P1")
        self.assertEqual(result["primary_resume_number"], 1)
        self.assertIn("P4", result["secondary_profiles"])
        selected = {fact["id"] for fact in result["selected_facts"]}
        self.assertIn("SPORT_004", selected)
        self.assertIn("UDM_001", selected)
        self.assertTrue(result["human_review_required"])

    def test_profile_codes_map_to_the_actual_resume_numbers(self):
        self.assertEqual(
            _PROFILE_TO_RESUME,
            {"P1": 1, "P2": 4, "P3": 3, "P4": 5, "P5": 2},
        )

    def test_generic_corporate_events_do_not_automatically_select_sports_profile(self):
        result = select_candidate_profile(
            {
                "title": "Менеджер корпоративных мероприятий",
                "description": "Организация деловых конференций и клиентских встреч.",
            },
            _registry(),
        )
        self.assertNotEqual(result["primary_profile"], "P1")

    
    def test_generic_project_checks_and_risks_do_not_select_security_profile(self):
        result = select_candidate_profile(
            {
                "title": "Заместитель начальника управления",
                "description": (
                    "Координация подразделений, управление проектами, проверка "
                    "исполнения задач, оценка рисков сроков и контроль регламентов."
                ),
            },
            _registry(),
        )
        self.assertEqual(result["primary_profile"], "P5")

    def test_explicit_counterparty_screening_still_selects_security_profile(self):
        result = select_candidate_profile(
            {
                "title": "Руководитель направления",
                "description": (
                    "Проверка контрагентов, оценка благонадёжности, due diligence "
                    "и соблюдение требований комплаенса."
                ),
            },
            _registry(),
        )
        self.assertEqual(result["primary_profile"], "P3")

    def test_bare_counterparty_mention_does_not_select_security_profile(self):
        result = select_candidate_profile(
            {
                "title": "Менеджер по договорной работе",
                "description": (
                    "Согласование договоров, замечания контрагентов, переговоры "
                    "и подготовка коммерческих предложений."
                ),
            },
            _registry(),
        )
        self.assertEqual(result["primary_profile"], "P4")

    def test_counterparty_risk_phrase_remains_a_security_anchor(self):
        result = select_candidate_profile(
            {
                "title": "Специалист по оценке рисков",
                "description": "Финансовый анализ, риски контрагентов, английский Intermediate.",
            },
            _registry(),
        )
        self.assertEqual(result["primary_profile"], "P3")

    def test_missing_requirements_are_reported_as_internal_gaps(self):
        result = select_candidate_profile(
            {
                "title": "Менеджер спортивных мероприятий",
                "description": "Бюджет 5 млн рублей, волонтёры, SMM, более 500 участников.",
            },
            _registry(),
        )

        codes = {gap["code"] for gap in result["gaps"]}
        self.assertTrue(
            {"budget_management", "volunteer_programs", "smm_content", "large_scale_requirement"} <= codes
        )


if __name__ == "__main__":
    unittest.main()


class SportsSelectorDomainGuardTests(unittest.TestCase):
    def test_incidental_sport_mention_does_not_select_sports_profile(self):
        result = select_candidate_profile(
            {
                "title": "Начальник производственно-технического отдела",
                "description": (
                    "Координация эксплуатации объектов и инфраструктуры. "
                    "Компания поддерживает корпоративный спорт сотрудников."
                ),
            },
            _registry(),
        )
        self.assertNotEqual(result["primary_profile"], "P1")
        selected = {fact["id"] for fact in result["selected_facts"]}
        self.assertNotIn("SPORT_001", selected)
        self.assertNotIn("SPORT_002", selected)
        self.assertNotIn("SPORT_004", selected)

    def test_explicit_sports_event_still_selects_sports_profile(self):
        result = select_candidate_profile(
            {
                "title": "Руководитель спортивных мероприятий",
                "description": "Организация турниров и соревнований с федерациями.",
            },
            _registry(),
        )
        self.assertEqual(result["primary_profile"], "P1")


    def test_corporate_sports_benefit_list_does_not_activate_sports_context(self):
        result = select_candidate_profile(
            {
                "title": "Комплектовщик",
                "description": (
                    "Социальный пакет. Спортивные клубы: футбол, волейбол, бег, "
                    "шахматы, киберспорт. Оформление по ТК РФ."
                ),
            },
            _registry(),
        )
        self.assertFalse(result["has_sport_context"])
        self.assertEqual(result["domain"], "general")
        self.assertNotIn("sports_events", result["vacancy_topics"])
        self.assertFalse(any(fact["id"].startswith("SPORT_") for fact in result["selected_facts"]))

    def test_russian_federation_and_federal_law_are_not_sports_anchors(self):
        result = select_candidate_profile(
            {
                "title": "Специалист по документообороту",
                "description": (
                    "Взаимодействие с Российской Федерацией, соблюдение федерального "
                    "законодательства и требований нормативных актов."
                ),
            },
            _registry(),
        )
        self.assertFalse(result["has_sport_context"])
        self.assertEqual(result["domain"], "general")
        self.assertNotIn("sports_organizations", result["vacancy_topics"])
        self.assertFalse(any(fact["id"].startswith("SPORT_") for fact in result["selected_facts"]))

    def test_explicit_sports_federation_remains_a_valid_sports_anchor(self):
        result = select_candidate_profile(
            {
                "title": "Менеджер спортивной федерации",
                "description": "Координация проектов и взаимодействие с партнёрами.",
            },
            _registry(),
        )
        self.assertTrue(result["has_sport_context"])
        self.assertEqual(result["primary_profile"], "P1")
        self.assertIn("sports_organizations", result["vacancy_topics"])
