import json
import unittest
from unittest.mock import Mock, patch

from application_assistant.drafting import (
    DraftingError,
    build_letter_messages,
    generate_cover_letter,
    validate_letter_draft,
)
from application_assistant.ollama_client import OllamaClient


FACTS = [
    {
        "id": "SPORT_001",
        "text": "Участвовал в подготовке и проведении около 100 спортивных мероприятий, преимущественно международного уровня.",
        "confidence": "confirmed",
    },
    {
        "id": "SPORT_002",
        "text": "Обеспечивал полный цикл операционной подготовки спортивных объектов и координировал подрядчиков.",
        "confidence": "confirmed",
    },
]


class DraftingTests(unittest.TestCase):
    def test_prompt_contains_only_selected_verified_facts(self):
        messages = build_letter_messages(
            {
                "title": "Руководитель спортивных проектов",
                "company": "Спортивная организация",
                "raw_text": "Организация спортивных мероприятий.",
            },
            {"primary_resume_number": 1, "selected_facts": FACTS},
        )
        self.assertEqual(messages[0]["role"], "system")
        self.assertIn("SPORT_001", messages[1]["content"])
        self.assertNotIn("candidate_facts.json", messages[1]["content"])
        self.assertIn("Не выдумывай", messages[0]["content"])

    def test_no_selected_facts_prevents_generation(self):
        with self.assertRaises(DraftingError):
            build_letter_messages(
                {"title": "Любая вакансия"},
                {"primary_resume_number": 1, "selected_facts": []},
            )

    def test_valid_draft_passes_with_numbers_supported_by_facts(self):
        letter = (
            "Здравствуйте! Мой опыт подготовки спортивных мероприятий и объектов "
            "позволяет предметно включиться в задачи вашей организации. Я участвовал "
            "в подготовке и проведении около 100 спортивных мероприятий, преимущественно "
            "международного уровня. Обеспечивал полный цикл операционной подготовки "
            "спортивных объектов — от обследования площадок и технических заданий "
            "до координации подрядчиков, контроля готовности и сопровождения мероприятий. "
            "Буду рад обсудить, как этот опыт может быть полезен вашей команде."
        )
        warnings = validate_letter_draft(letter, ["SPORT_001", "SPORT_002"], FACTS)
        self.assertEqual(warnings, [])

    def test_unsupported_numbers_and_forbidden_terms_are_flagged(self):
        letter = (
            "Я идеально подхожу на эту роль и управлял бюджетом в 5 млн рублей. "
            "У меня более 500 мероприятий и опыт работы за рубежом. "
            "Я работал со стейкхолдерами, управлял процессами, оптимизировал цепочки проектов и обеспечивал заключение договоров."
        )
        warnings = validate_letter_draft(letter, ["SPORT_001"], FACTS)
        joined = " ".join(warnings).lower()
        self.assertIn("бюджет", joined)
        self.assertIn("стейкхолдер", joined)
        self.assertIn("рубежом", joined)
        self.assertIn("числа", joined)
        self.assertIn("договор", joined)
        self.assertIn("процессами", joined)

    def test_unknown_fact_ids_are_flagged(self):
        warnings = validate_letter_draft(
            "Короткий текст.",
            ["NOT_IN_REGISTRY"],
            FACTS,
        )
        self.assertTrue(any("NOT_IN_REGISTRY" in warning for warning in warnings))

    def test_generate_cover_letter_returns_manual_review_status(self):
        letter = (
            "Здравствуйте! Участвовал в подготовке и проведении около 100 спортивных "
            "мероприятий, преимущественно международного уровня. Обеспечивал полный "
            "цикл операционной подготовки спортивных объектов и координировал подрядчиков. "
            "Могу применить этот опыт при подготовке ваших проектов, взаимодействии "
            "с техническими исполнителями и обеспечении готовности площадок. "
            "Буду рад подробнее обсудить задачи и возможный формат сотрудничества."
        )

        class FakeClient:
            def chat_json(self, messages):
                self.messages = messages
                return {
                    "content": json.dumps(
                        {
                            "letter": letter,
                            "used_fact_ids": ["SPORT_001", "SPORT_002"],
                            "warnings": [],
                        },
                        ensure_ascii=False,
                    ),
                    "model": "qwen3:4b",
                }

        result = generate_cover_letter(
            FakeClient(),
            {"title": "Руководитель спортивных проектов"},
            {"primary_resume_number": 1, "selected_facts": FACTS},
        )
        self.assertEqual(result["model"], "qwen3:4b")
        self.assertEqual(result["used_fact_ids"], ["SPORT_001", "SPORT_002"])
        self.assertTrue(result["human_review_required"])
        self.assertIn("проверка", result["status"])


    def test_malformed_json_gets_one_repair_attempt(self):
        letter = (
            "Здравствуйте! Участвовал в подготовке и проведении около 100 спортивных "
            "мероприятий, преимущественно международного уровня. Обеспечивал полный "
            "цикл операционной подготовки спортивных объектов и координировал подрядчиков. "
            "Могу применить этот опыт при подготовке ваших проектов, взаимодействии "
            "с техническими исполнителями и обеспечении готовности площадок. "
            "Буду рад подробнее обсудить задачи и возможный формат сотрудничества."
        )

        class RepairClient:
            def __init__(self):
                self.calls = []

            def chat_json(self, messages):
                self.calls.append(messages)
                if len(self.calls) == 1:
                    return {"content": "Вот письмо: формат JSON нарушен", "model": "qwen3:4b"}
                return {
                    "content": json.dumps(
                        {
                            "letter": letter,
                            "used_fact_ids": ["SPORT_001", "SPORT_002"],
                            "warnings": [],
                        },
                        ensure_ascii=False,
                    ),
                    "model": "qwen3:4b",
                }

        client = RepairClient()
        result = generate_cover_letter(
            client,
            {"title": "Руководитель спортивных проектов"},
            {"primary_resume_number": 1, "selected_facts": FACTS},
        )
        self.assertEqual(len(client.calls), 2)
        self.assertIn("Исправь только формат", client.calls[1][-1]["content"])
        self.assertEqual(result["used_fact_ids"], ["SPORT_001", "SPORT_002"])

    def test_two_malformed_json_responses_return_diagnostic_error(self):
        class BrokenClient:
            def chat_json(self, messages):
                return {"content": "не JSON", "model": "qwen3:4b"}

        with self.assertRaisesRegex(DraftingError, "дважды вернула некорректный JSON"):
            generate_cover_letter(
                BrokenClient(),
                {"title": "Руководитель спортивных проектов"},
                {"primary_resume_number": 1, "selected_facts": FACTS},
            )

    def test_ollama_client_disables_thinking_and_keeps_model_loaded(self):
        client = OllamaClient(
            model="qwen3:4b",
            think=False,
            keep_alive="10m",
        )
        fake_response = Mock()
        fake_response.json.return_value = {
            "message": {"content": '{"ok": true}'},
            "model": "qwen3:4b",
        }

        with patch(
            "application_assistant.ollama_client.requests.post",
            return_value=fake_response,
        ) as post:
            client.chat_json([{"role": "user", "content": "test"}])

        payload = post.call_args.kwargs["json"]
        self.assertIs(payload["think"], False)
        self.assertEqual(payload["keep_alive"], "10m")
        self.assertEqual(payload["options"]["num_predict"], 450)

    def test_ollama_client_rejects_non_local_hosts(self):
        with self.assertRaises(ValueError):
            OllamaClient(base_url="https://example.com", model="qwen3:4b")


if __name__ == "__main__":
    unittest.main()
