import json
import unittest
from pathlib import Path

from application_assistant.planning import build_application_plans
from application_assistant.selector import select_candidate_profile


ROOT = Path(__file__).resolve().parents[1]


def _real_registry():
    with (ROOT / "data" / "candidate_facts.json").open(encoding="utf-8") as file:
        return json.load(file)


def _selected_ids(result):
    return {fact["id"] for fact in result["selected_facts"]}


class CandidateFactRelevanceTests(unittest.TestCase):
    def test_corporate_events_without_competition_anchors_do_not_pull_sports_facts(self):
        result = select_candidate_profile(
            {
                "vacancy_id": "139293527",
                "title": "Менеджер корпоративных мероприятий / Event",
                "description": (
                    "Организация корпоративных спортивных мероприятий, более 500 мероприятий, "
                    "бюджеты от 5 млн рублей, подрядчики, логистика, корпоративный спорт."
                ),
            },
            _real_registry(),
        )

        selected = _selected_ids(result)
        self.assertNotIn("SPORT_001", selected)
        self.assertNotIn("SPORT_002", selected)
        self.assertNotIn("SPORT_003", selected)
        self.assertNotIn("SPORT_004", selected)
        self.assertNotIn("SPORT_005", selected)
        self.assertNotIn("DYNAMO_001", selected)
        self.assertEqual(result["primary_profile"], "P5")
        self.assertIn("large_scale_requirement", {gap["code"] for gap in result["gaps"]})

    def test_sports_tournament_selects_verified_sports_facts(self):
        result = select_candidate_profile(
            {
                "title": "Руководитель спортивных проектов",
                "description": (
                    "Подготовка турниров и соревнований, работа с федерациями, "
                    "подготовка спортивных объектов и координация подрядчиков."
                ),
            },
            _real_registry(),
        )
        selected = _selected_ids(result)
        self.assertTrue({"SPORT_001", "SPORT_002", "SPORT_004", "SPORT_006"} <= selected)

    def test_corporate_b2b_vacancy_prioritizes_client_and_negotiation_evidence(self):
        result = select_candidate_profile(
            {
                "title": "Менеджер по продажам и партнёрствам",
                "description": (
                    "Корпоративные партнёры, действующие клиенты, B2B-переговоры, "
                    "коммерческие предложения и сопровождение договоров."
                ),
            },
            _real_registry(),
        )

        selected = _selected_ids(result)
        self.assertTrue({"UDM_001", "UDM_002", "UDM_003", "UDM_004", "UDM_005", "UDM_CURRENT_001"} <= selected)
        self.assertNotIn("SPORT_004", selected)
        self.assertNotIn("DYNAMO_001", selected)

    def test_counterparty_security_vacancy_uses_security_and_due_diligence_facts(self):
        result = select_candidate_profile(
            {
                "title": "Руководитель направления экономической безопасности",
                "description": (
                    "Проверка контрагентов, due diligence, комплаенс, оценка рисков, "
                    "проверочные мероприятия и взаимодействие с государственными структурами."
                ),
            },
            _real_registry(),
        )

        selected = _selected_ids(result)
        self.assertTrue({"UDM_008", "AEROMAX_003", "AEROMAX_004", "AEROMAX_005"} <= selected)
        self.assertNotIn("DYNAMO_001", selected)

    def test_security_director_requirements_are_flagged_as_unverified(self):
        result = select_candidate_profile(
            {
                "title": "Руководитель направления экономической безопасности",
                "description": (
                    "Проверка контрагентов, due diligence, внутренние расследования, "
                    "руководство службой безопасности, AML/KYC."
                ),
            },
            _real_registry(),
        )
        codes = {gap["code"] for gap in result["gaps"]}
        self.assertTrue(
            {"counterparty_due_diligence", "internal_investigations", "security_service_management", "aml_sanctions"} <= codes
        )

    def test_general_operations_vacancy_uses_aeromax_and_operational_support_facts(self):
        result = select_candidate_profile(
            {
                "title": "Руководитель операционного направления",
                "description": (
                    "Операционная координация дочерних обществ, решение текущих проблем, "
                    "межфункциональное взаимодействие и сопровождение проектов."
                ),
            },
            _real_registry(),
        )

        selected = _selected_ids(result)
        self.assertTrue({"AEROMAX_001", "AEROMAX_002"} <= selected)
        for unrelated in (
            "AEROMAX_007", "UDM_001", "UDM_005", "UDM_006",
            "UDM_007", "UDM_CURRENT_003", "DYNAMO_006", "SPORT_003",
        ):
            self.assertNotIn(unrelated, selected)
        self.assertNotIn("DYNAMO_001", selected)

    def test_it_security_vacancy_does_not_receive_counterparty_or_hr_facts(self):
        result = select_candidate_profile(
            {
                "title": "Специалист по информационной безопасности",
                "description": (
                    "IT-безопасность, контроль доступа, кибербезопасность, "
                    "реагирование на инциденты и защита информационных систем."
                ),
            },
            _real_registry(),
        )
        selected = _selected_ids(result)
        self.assertEqual(selected, set())

    def test_personnel_security_vacancy_does_not_confuse_hr_administration_with_security(self):
        result = select_candidate_profile(
            {
                "title": "Специалист по кадровой безопасности",
                "description": (
                    "Проверка кандидатов, внутренняя безопасность, "
                    "кадровая безопасность и контроль рисков персонала."
                ),
            },
            _real_registry(),
        )
        selected = _selected_ids(result)
        self.assertNotIn("DYNAMO_001", selected)
        self.assertNotIn("DYNAMO_002", selected)

    def test_clarification_only_facts_are_never_selected_automatically(self):
        registry = _real_registry()
        registry["facts"].append(
            {
                "id": "TEST_CLARIFY",
                "category": "уточнение",
                "fact": "Факт требует дополнительного подтверждения.",
                "safe_wording": "Непроверенная формулировка.",
                "confidence": "clarify",
                "profiles": ["P1"],
                "relevance_tags": ["sports_events"],
            }
        )
        result = select_candidate_profile(
            {
                "title": "Руководитель спортивных мероприятий",
                "description": "Организация спортивных мероприятий и турниров.",
            },
            registry,
        )
        self.assertNotIn("TEST_CLARIFY", _selected_ids(result))

    def test_every_registry_fact_has_relevance_tags(self):
        facts = _real_registry()["facts"]
        missing = [fact["id"] for fact in facts if not fact.get("relevance_tags")]
        self.assertEqual(missing, [])

    def test_excel_plan_explains_why_each_fact_was_selected_in_russian(self):
        plans = build_application_plans(
            [
                {
                    "vacancy_id": "139293527",
                    "title": "Руководитель спортивных проектов",
                    "company": "Тест",
                    "url": "https://hh.ru/vacancy/139293527",
                    "total_score": 90,
                    "raw_text": (
                        "Подготовка спортивных турниров и соревнований, работа с федерациями, "
                        "подрядчики, логистика и подготовка спортивных площадок."
                    ),
                }
            ],
            _real_registry(),
        )
        self.assertEqual(len(plans), 1)
        self.assertIn("спорт и мероприятия", plans[0]["facts"])
        self.assertIn("подрядчики", plans[0]["facts"])


if __name__ == "__main__":
    unittest.main()
