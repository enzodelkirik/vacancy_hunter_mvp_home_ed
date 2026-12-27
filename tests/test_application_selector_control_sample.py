"""Calibration fixtures based on the previously reviewed 23-vacancy sample.

These are concise summaries of the vacancies, not replacements for their original
full descriptions. Expected resume numbers preserve the earlier human assessment.
"""
import unittest

from application_assistant.selector import select_candidate_profile


CONTROL_SAMPLE = [
    ("139293527", "Менеджер корпоративных мероприятий / Event",
     "Организация корпоративных спортивных мероприятий, более 500 мероприятий, бюджет от 5 млн рублей, работа с подрядчиками, логистика, корпоративный спорт.", "P5", 2),
    ("140075907", "EVENT / Senior Account Director — A&A Sports",
     "Спортивное маркетинговое агентство, event-проекты, спонсорство, партнёры, работа с клиентами, спортивная индустрия; требуется опыт в агентстве от 3 лет.", "P2", 4),
    ("139874060", "Руководитель операционного направления",
     "Операционное управление аутсорсинговой компанией, корпоративные клиенты, договоры, руководство командой, оказание услуг.", "P5", 2),
    ("139153278", "Руководитель экономической и собственной безопасности",
     "Экономическая безопасность, собственная безопасность, проверка контрагентов, внутренние расследования, комплаенс.", "P3", 3),
    ("139784871", "Руководитель проектов — Лемана Тех",
     "Управление проектами, межфункциональная координация, внедрение процессов, цифровые проекты в ритейле.", "P5", 2),
    ("139967820", "Руководитель проектов — Наш спорт",
     "Спортивный GIS/IT-проект, государственные контракты, координация проекта; требуется 5 лет IT и госконтрактов.", "P5", 2),
    ("139423865", "Операционный директор — NBK Finance / Moonvit",
     "FMCG, спортивное питание, P&L, логистика, операционное управление, коммерческая деятельность.", "P5", 2),
    ("139803727", "Руководитель направления безопасности — УБРиР",
     "Безопасность юридических лиц, проверка контрагентов, due diligence, оценка рисков, экономическая безопасность.", "P3", 3),
    ("140223303", "Специалист по безопасности персонала — Доминант",
     "Кадровая безопасность, проверка кандидатов, внутренняя безопасность, кадровые процессы.", "P3", 3),
    ("140075998", "Главный специалист по проверке клиентов",
     "Проверка клиентов и контрагентов, due diligence, анализ рисков, комплаенс.", "P3", 3),
    ("139180436", "Главный специалист по организационному развитию — Аэрофлот",
     "Организационное развитие, бизнес-процессы, регламенты, документация, координация.", "P5", 2),
    ("139919660", "Заместитель операционного директора — Таврида",
     "Спортивные и event-проекты, организация мероприятий, договоры, сметы, подрядчики, операционная координация.", "P5", 2),
    ("140163965", "Ведущий специалист по безопасности",
     "Экономическая безопасность, проверка контрагентов, внутренние расследования, предотвращение рисков.", "P3", 3),
    ("139738454", "Менеджер спортивных проектов / Account Manager — Mastermind",
     "Спортивные проекты, работа с клиентами, партнёрские коммуникации, event-проекты.", "P2", 4),
    ("140249398", "Помощник руководителя — Газпром нефть",
     "Поддержка руководителя, координация поручений, графики, документы, коммуникации.", "P5", 2),
    ("137924844", "Специалист по информационной безопасности",
     "Информационная безопасность, IT-безопасность, контроль доступа, кибербезопасность, реагирование на инциденты.", "P3", 3),
    ("139986519", "Специалист по оценке рисков — Технопарк Ногинск",
     "Оценка рисков, финансовый анализ, риски контрагентов, требуется английский Intermediate.", "P3", 3),
    ("140255355", "Агент по спонсорству и партнёрствам — KAVKAZ TREK",
     "Спонсорство, спортивные партнёрства, привлечение партнёров, холодный поиск, комиссия 4% без фиксированной части.", "P2", 4),
    ("140025630", "Руководитель направления брендинга и спортивного спонсорства — Maxima.tech",
     "Спортивное спонсорство, брендинг, маркетинг, спортивные проекты, партнёрства; контекст betting/gaming требует проверки.", "P2", 4),
    ("139969766", "Специалист по безопасности розничной сети",
     "Безопасность розничной сети, предотвращение потерь, инциденты, расследования, аналитика безопасности.", "P3", 3),
    ("140224111", "Менеджер по продажам и партнёрствам — Legal Media",
     "Корпоративные партнёры, действующие клиенты, спонсорство, B2B-переговоры, коммерческие предложения; фикс 100 тысяч плюс KPI.", "P4", 5),
    ("139852895", "Менеджер статистики — Ruscore",
     "Футбол, хоккей, теннис, спортивная статистика, анализ матчей; смены 2/2, рутинная обработка данных.", "P1", 1),
    ("140461315", "Руководитель проектов развития спорта / event, международные рынки",
     "Развитие спортивных и event-проектов, международные рынки, организация мероприятий, партнёрства, управление командой; английский B2/C1.", "P1", 1),
]


class ApplicationSelectorControlSampleTests(unittest.TestCase):
    def test_all_23_control_vacancies_match_previous_primary_resume_choice(self):
        registry = {"facts": []}
        mismatches = []
        for vacancy_id, title, description, expected_profile, expected_resume in CONTROL_SAMPLE:
            with self.subTest(vacancy_id=vacancy_id, title=title):
                result = select_candidate_profile(
                    {"vacancy_id": vacancy_id, "title": title, "description": description},
                    registry,
                )
                if (
                    result["primary_profile"] != expected_profile
                    or result["primary_resume_number"] != expected_resume
                ):
                    mismatches.append(
                        f"{vacancy_id}: expected {expected_profile}/resume {expected_resume}, "
                        f"got {result['primary_profile']}/resume {result['primary_resume_number']}"
                    )
                self.assertTrue(result["human_review_required"])
        self.assertEqual(mismatches, [])

    def test_generic_corporate_sports_events_do_not_select_sports_resume(self):
        result = select_candidate_profile(
            {
                "title": "Менеджер корпоративных мероприятий / Event",
                "description": "Организация корпоративных спортивных мероприятий, подрядчики, логистика и бюджеты.",
            },
            {"facts": []},
        )
        self.assertNotEqual(result["primary_profile"], "P1")
        self.assertNotEqual(result["primary_profile"], "P2")

    def test_sports_tournament_and_federation_select_resume_one(self):
        result = select_candidate_profile(
            {
                "title": "Руководитель спортивных проектов",
                "description": "Подготовка турниров и соревнований, работа с федерациями и клубами.",
            },
            {"facts": []},
        )
        self.assertEqual(result["primary_resume_number"], 1)

    def test_sports_nutrition_operations_role_is_not_misclassified_as_sports_events(self):
        result = select_candidate_profile(
            {
                "title": "Операционный директор",
                "description": "FMCG, спортивное питание, P&L, логистика и операционное управление.",
            },
            {"facts": []},
        )
        self.assertEqual(result["primary_resume_number"], 2)

    def test_sports_account_management_uses_sports_partnership_resume(self):
        result = select_candidate_profile(
            {
                "title": "Менеджер спортивных проектов / Account Manager",
                "description": "Работа с клиентами и партнёрские коммуникации в спортивных проектах.",
            },
            {"facts": []},
        )
        self.assertEqual(result["primary_resume_number"], 4)

    def test_corporate_b2b_partnership_role_uses_corporate_clients_resume(self):
        result = select_candidate_profile(
            {
                "title": "Менеджер по продажам и партнёрствам",
                "description": "Корпоративные партнёры, действующие клиенты, B2B-переговоры.",
            },
            {"facts": []},
        )
        self.assertEqual(result["primary_resume_number"], 5)


if __name__ == "__main__":
    unittest.main()
