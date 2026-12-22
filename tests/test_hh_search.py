"""Offline regression tests for the HH.ru search/parser layer.

These tests use HTML snippets and never make network requests.
Run from the repository root:
    python -m unittest discover -s tests -v
"""

import unittest
from unittest.mock import patch

import requests
from bs4 import BeautifulSoup

from config import Settings
from hh_search import HHPageStructureError, HHSearcher


class HHSearchParserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.settings = Settings.load("config.json")
        cls.searcher = HHSearcher(cls.settings)

    def salary(self, text):
        soup = BeautifulSoup(
            f'<div data-qa="vacancy-salary">{text}</div>',
            "html.parser",
        )
        return self.searcher._extract_salary(soup.select_one("[data-qa='vacancy-salary']"))

    def test_salary_range_extracts_both_bounds_and_net_flag(self):
        raw, salary_from, salary_to, currency, gross = self.salary(
            "от 200 000 до 300 000 ₽ на руки"
        )
        self.assertEqual(salary_from, 200000)
        self.assertEqual(salary_to, 300000)
        self.assertFalse(gross)
        self.assertTrue(currency)

    def test_gross_salary_is_detected(self):
        raw, salary_from, salary_to, currency, gross = self.salary(
            "от 230 000 ₽ до вычета налогов"
        )
        self.assertEqual(salary_from, 230000)
        self.assertIsNone(salary_to)
        self.assertTrue(gross)

    def test_upper_only_salary_is_stored_as_upper_bound(self):
        raw, salary_from, salary_to, currency, gross = self.salary(
            "до 250 000 ₽"
        )
        self.assertIsNone(salary_from)
        self.assertEqual(salary_to, 250000)

    def test_search_page_extracts_vacancy_card_without_network(self):
        html = """
        <article data-qa="vacancy-serp__vacancy">
          <a data-qa="serp-item__title" href="/vacancy/12345678">
            Руководитель спортивных проектов
          </a>
          <span data-qa="vacancy-serp__vacancy-compensation">от 200 000 ₽ на руки</span>
          <span data-qa="vacancy-serp__vacancy-address">Москва</span>
          <span data-qa="vacancy-serp__vacancy-employer-text">Тестовая компания</span>
        </article>
        """
        vacancies, excluded, raw_count = self.searcher._parse_search_page(
            html, source_query="руководитель спортивных проектов"
        )
        self.assertEqual(raw_count, 1)
        self.assertEqual(excluded, 0)
        self.assertEqual(len(vacancies), 1)
        item = vacancies[0]
        self.assertEqual(item["vacancy_id"], "12345678")
        self.assertEqual(item["title"], "Руководитель спортивных проектов")
        self.assertEqual(item["company"], "Тестовая компания")
        self.assertEqual(item["salary_from"], 200000)
        self.assertEqual(item["source_queries"], ["руководитель спортивных проектов"])

    def test_search_page_falls_back_to_vacancy_links_in_article_cards(self):
        html = """
        <html><body>
          <article data-qa="vacancy-serp__vacancy">
            <a href="/vacancy/87654321">Руководитель проектов</a>
            <span data-qa="vacancy-serp__vacancy-employer-text">Компания Б</span>
          </article>
        </body></html>
        """
        vacancies, excluded, raw_count = self.searcher._parse_search_page(html, "руководитель проектов")
        self.assertEqual(raw_count, 1)
        self.assertEqual(excluded, 0)
        self.assertEqual(len(vacancies), 1)
        self.assertEqual(vacancies[0]["vacancy_id"], "87654321")
        self.assertEqual(vacancies[0]["title"], "Руководитель проектов")
        self.assertEqual(vacancies[0]["company"], "Компания Б")

    def test_detail_page_with_only_generic_marker_is_rejected(self):
        html = """
        <html><body>
          <div data-qa="vacancy-description">Текст без заголовка вакансии</div>
        </body></html>
        """
        with self.assertRaises(HHPageStructureError):
            self.searcher._parse_vacancy_page(html)

    def test_explicit_no_results_page_is_a_valid_empty_result(self):
        html = """
        <html><body>
          <main>
            <h1>По вашему запросу ничего не найдено</h1>
            <p>Попробуйте изменить параметры поиска.</p>
          </main>
        </body></html>
        """
        vacancies, excluded, raw_count = self.searcher._parse_search_page(html, "редкая вакансия")
        self.assertEqual(vacancies, [])
        self.assertEqual(excluded, 0)
        self.assertEqual(raw_count, 0)

    def test_unrecognized_search_page_is_not_silently_treated_as_zero_results(self):
        html = "<html><body><h1>Новая версия страницы поиска</h1></body></html>"
        with self.assertRaises(HHPageStructureError):
            self.searcher._parse_search_page(html, "руководитель проектов")

    def test_captcha_or_access_block_is_reported_as_page_structure_error(self):
        html = """
        <html><body>
          <h1>Подтвердите, что вы не робот</h1>
          <div id="captcha">captcha challenge</div>
        </body></html>
        """
        with self.assertRaises(HHPageStructureError):
            self.searcher._parse_search_page(html, "спорт")

    def test_search_page_with_title_links_but_no_vacancy_ids_is_rejected(self):
        html = """
        <html><body>
          <a data-qa="serp-item__title" href="/employer/123">Не вакансия</a>
        </body></html>
        """
        with self.assertRaises(HHPageStructureError):
            self.searcher._parse_search_page(html, "спорт")

    def test_vacancy_detail_page_extracts_description_and_fields(self):
        html = """
        <html><body>
          <h1 data-qa="vacancy-title">Руководитель спортивных проектов</h1>
          <div data-qa="vacancy-company-name">Тестовая компания</div>
          <div data-qa="vacancy-salary">от 200 000 ₽ на руки</div>
          <div data-qa="vacancy-experience">Опыт 3–6 лет</div>
          <div data-qa="vacancy-view-location">Москва</div>
          <div data-qa="vacancy-description">
            <p>Управление спортивными проектами.</p>
            <p>Работа с партнёрами и подрядчиками.</p>
          </div>
          <div data-qa="vacancy-publication-date">
            Опубликована <time datetime="2026-12-20T10:00:00+0300"></time>
          </div>
        </body></html>
        """
        parsed = self.searcher._parse_vacancy_page(html)
        self.assertEqual(parsed["company"], "Тестовая компания")
        self.assertEqual(parsed["salary_from"], 200000)
        self.assertEqual(parsed["city"], "Москва")
        self.assertIn("Управление спортивными проектами.", parsed["raw_text"])
        self.assertEqual(parsed["published_at"], "2026-12-20T10:00:00+0300")

    def test_publication_date_does_not_take_unrelated_first_time_element(self):
        html = """
        <html><body>
          <time datetime="2026-12-22T09:00:00+0300">Время смены</time>
          <div data-qa="vacancy-publication-date">
            Опубликована <time datetime="2026-12-20T10:00:00+0300"></time>
          </div>
        </body></html>
        """
        soup = BeautifulSoup(html, "html.parser")
        self.assertEqual(
            self.searcher._extract_published_at(soup),
            "2026-12-20T10:00:00+0300",
        )

    def test_publication_date_returns_empty_when_only_unrelated_time_exists(self):
        soup = BeautifulSoup(
            '<time datetime="2026-12-22T09:00:00+0300">Время смены</time>',
            "html.parser",
        )
        self.assertEqual(self.searcher._extract_published_at(soup), "")

    def test_label_extraction_does_not_consume_large_unrelated_parent(self):
        html = """
        <div>
          <div><span>Занятость</span><span>Полная занятость</span></div>
          <div><span>График работы</span><span>5/2</span></div>
          <div>Дополнительная информация, не относящаяся к графику.</div>
        </div>
        """
        soup = BeautifulSoup(html, "html.parser")
        self.assertEqual(self.searcher._extract_field_by_label(soup, r"Занятость"), "Полная занятость")
        self.assertEqual(self.searcher._extract_field_by_label(soup, r"График\s+работы"), "5/2")

    def test_security_vacancy_text_is_not_mistaken_for_a_captcha_page(self):
        html = """
        <html><body>
          <h1 data-qa="vacancy-title">Специалист по безопасности</h1>
          <div data-qa="vacancy-company-name">Тестовая компания</div>
          <div data-qa="vacancy-description">
            Проверка безопасности контрагентов и оценка рисков.
          </div>
        </body></html>
        """
        parsed = self.searcher._parse_vacancy_page(html)
        self.assertEqual(parsed["company"], "Тестовая компания")
        self.assertIn("Проверка безопасности контрагентов", parsed["raw_text"])

    def test_unrecognized_vacancy_detail_page_is_rejected(self):
        html = "<html><body><h1>Доступ ограничен</h1><p>Попробуйте позже</p></body></html>"
        with self.assertRaises(HHPageStructureError):
            self.searcher._parse_vacancy_page(html)

    def test_failed_detail_page_is_counted_and_keeps_search_running(self):
        settings = Settings.load("config.json")
        settings.queries = ["one"]
        settings.search["max_cards_per_run"] = 10
        searcher = HHSearcher(settings)
        searcher._sleep = lambda: None
        searcher.search_query = lambda query: [{
            "vacancy_id": "99887766",
            "title": "Руководитель проектов",
            "company": "Компания",
            "area": "Москва",
            "url": "https://hh.ru/vacancy/99887766",
            "source_queries": [query],
            "raw_text": "",
        }]

        def fail_detail(vacancy):
            raise HHPageStructureError("HTML-разметка карточки изменилась")

        searcher._load_vacancy_details = fail_detail
        loaded, stats = searcher.search_all_with_stats()

        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0]["vacancy_id"], "99887766")
        self.assertEqual(loaded[0]["raw_text"], "")
        self.assertEqual(stats["detail_failed_count"], 1)
        self.assertEqual(stats["detail_failures"][0]["vacancy_id"], "99887766")
        self.assertIn("разметка", stats["detail_failures"][0]["error"])

    @staticmethod
    def _http_response(status, url="https://hh.ru/search/vacancy", headers=None):
        response = requests.Response()
        response.status_code = status
        response.url = url
        response.headers.update(headers or {})
        response._content = b"<html><body>test</body></html>"
        return response

    def test_request_retries_server_error_then_returns_success(self):
        searcher = HHSearcher(Settings.load("config.json"))
        failed = self._http_response(503)
        success = self._http_response(200)
        with patch.object(searcher.session, "get", side_effect=[failed, success]) as get_mock:
            with patch("hh_search.time.sleep") as sleep_mock:
                result = searcher._request("https://hh.ru/search/vacancy")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(get_mock.call_count, 2)
        sleep_mock.assert_called_once()

    def test_request_uses_retry_after_header_for_rate_limit(self):
        searcher = HHSearcher(Settings.load("config.json"))
        searcher.settings.search["max_retries"] = 2
        limited = self._http_response(429, headers={"Retry-After": "7"})
        success = self._http_response(200)
        with patch.object(searcher.session, "get", side_effect=[limited, success]):
            with patch("hh_search.time.sleep") as sleep_mock:
                searcher._request("https://hh.ru/search/vacancy")
        sleep_mock.assert_called_once_with(7.0)

    def test_request_does_not_sleep_after_final_server_error(self):
        searcher = HHSearcher(Settings.load("config.json"))
        searcher.settings.search["max_retries"] = 1
        with patch.object(searcher.session, "get", return_value=self._http_response(503)):
            with patch("hh_search.time.sleep") as sleep_mock:
                with self.assertRaisesRegex(RuntimeError, "HTTP 503"):
                    searcher._request("https://hh.ru/search/vacancy")
        sleep_mock.assert_not_called()

    def test_request_retries_timeout_and_reports_success(self):
        searcher = HHSearcher(Settings.load("config.json"))
        success = self._http_response(200)
        with patch.object(
            searcher.session,
            "get",
            side_effect=[requests.Timeout("read timed out"), success],
        ):
            with patch("hh_search.time.sleep") as sleep_mock:
                result = searcher._request("https://hh.ru/search/vacancy")
        self.assertEqual(result.status_code, 200)
        sleep_mock.assert_called_once()

    def test_request_fails_fast_on_forbidden_response(self):
        searcher = HHSearcher(Settings.load("config.json"))
        searcher.settings.search["max_retries"] = 3
        with patch.object(searcher.session, "get", return_value=self._http_response(403)) as get_mock:
            with self.assertRaisesRegex(RuntimeError, "HTTP 403"):
                searcher._request("https://hh.ru/search/vacancy")
        get_mock.assert_called_once()

    def test_request_rejects_redirect_to_login_page(self):
        searcher = HHSearcher(Settings.load("config.json"))
        response = self._http_response(200, url="https://hh.ru/account/login")
        with patch.object(searcher.session, "get", return_value=response):
            with self.assertRaisesRegex(HHPageStructureError, "страницу входа"):
                searcher._request("https://hh.ru/search/vacancy")

    def test_query_collection_is_unique_and_nonempty(self):
        queries = self.searcher.collect_queries()
        self.assertTrue(queries)
        normalized = [q.casefold() for q in queries]
        self.assertEqual(len(normalized), len(set(normalized)))

    def test_search_continues_after_failed_query_and_respects_card_limit(self):
        settings = Settings.load("config.json")
        settings.queries = ["first", "broken", "second", "third"]
        settings.search["max_cards_per_run"] = 2
        searcher = HHSearcher(settings)
        searcher._sleep = lambda: None

        calls = []

        def fake_search_query(query):
            calls.append(query)
            if query == "broken":
                raise RuntimeError("temporary HTTP 503")
            index = len([item for item in calls if item != "broken"])
            return [{
                "vacancy_id": str(1000 + index),
                "title": "Руководитель спортивных проектов",
                "company": f"Компания {index}",
                "area": "Москва",
                "url": f"https://hh.ru/vacancy/{1000 + index}",
                "source_queries": [query],
                "raw_text": "",
            }]

        searcher.search_query = fake_search_query
        searcher._load_vacancy_details = lambda vacancy: {
            **vacancy,
            "raw_text": "Тестовое описание",
        }

        loaded, stats = searcher.search_all_with_stats()

        self.assertEqual(calls, ["first", "broken", "second", "third"])
        self.assertEqual(len(loaded), 2)
        self.assertEqual(stats["query_count"], 4)
        self.assertEqual(stats["failed_query_count"], 1)
        self.assertEqual(stats["failed_queries"][0]["query"], "broken")
        self.assertEqual(stats["deferred_count"], 1)
        self.assertEqual(stats["max_cards_per_run"], 2)
        self.assertEqual(stats["loaded_count"], 2)


if __name__ == "__main__":
    unittest.main()
