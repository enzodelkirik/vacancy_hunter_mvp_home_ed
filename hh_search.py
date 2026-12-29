from __future__ import annotations

import logging
import random
import re
import time
from typing import Any, Callable
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from config import Settings


class HHPageStructureError(RuntimeError):
    """Raised when HH.ru returns HTML that is not a recognizable search/detail page."""


class HHSearcher:
    BASE_URL = "https://hh.ru"

    HARD_TITLE_EXCLUDES = [
        r"\bстажер\w*\b|\bстажёр\w*\b|\bintern\b|\bjunior\b|\bмладш\w*\b",
        r"\bsmm\b|\bтаргетолог\w*\b|\bкопирайтер\w*\b|\bдизайнер\w*\b|\bui/ux\b|\bбренд-?менеджер\w*\b",
        r"\bпвз\b|пункт\s+выдачи|курьер\w*|кладовщик\w*|кассир\w*|продавец-консультант\w*|консультант\s+торгового\s+зала|рекрутер\w*|бортпроводник\w*|диспетчер\w*|санитарк\w*|медсестр\w*|медицинск\w*\s+сестр\w*|врач\w*",
        r"\bтренер\w*\b|\bинструктор\w*\b|\bпедагог\w*\b|\bдоцент\w*\b|\bпроректор\w*\b|\bстюард\w*\b|\bконтролер-распорядител\w*\b",
        r"\bбухгалтер\w*\b|\bюрист\w*\b|\bюрисконсульт\w*\b|\bкадров\w*\s+делопроизводств\w*\b|\bохрана\s+труд\w*\b|\bпожарн\w*\s+безопасност\w*\b|\bмобилизацион\w*\b|\bго\s+и\s+чс\b",
        r"\bфармацевт\w*\b|\bпровизор\w*\b|\bуправляющ\w*\s+магазин\w*\b|\bдиректор\s+ресторан\w*\b|\bторгов\w*\s+сектор\w*\b|\bтаксопарк\w*\b",
        r"\bdevops\b|\bdwh\b|\bmdm\b|\bразработчик\w*\b|\bпрограммист\w*\b|\bbackend\b|\bfrontend\b|\bbi-?аналитик\w*\b",
        r"\bплотник\w*|\bремонтник\w*|\bэлектрогазосварщик\w*|\bначинающ\w*\s+специалист\w*\s+по\s+продажам\b",
        r"^(?:помощник|ассистент)\w*\s+(?:по\s+хозяйств\w*|в\s+офис\w*|офис-?менеджер\w*|по\s+закупк\w*|на\s+телефон\w*|по\s+работе\s+с\s+клиент\w*|менеджер\w*)",
        r"\bэлектрослесарь\w*|\bэлектромонт[её]р\w*|\bстаночник\w*|\bналадчик\w*|\bслесарь\w*|\bоператор\s+станк\w*|\bоператор\s+котельн\w*|\bоператор\s+очистн\w*|\bоператор\s+товарн\w*|\bоператор\s+технологическ\w*|\bоператор\s+поста\b|\bмашинист\w*|\bаппаратчик\w*|\bтрубопроводчик\w*|\bтракторист\w*|\bдозировщик\w*|\bсупервайзер\s+по\s+бурению\b|\bначальник\s+восстановительн\w*\s+поезд\w*|\bуборщик\w*|\bуборщиц\w*|\bразнорабоч\w*|\bмонтажник\w*|\bпрораб\w*|\bводител\w*",
        r"\bдиректор\s+магазин\w*|\bзаместитель\s+директора\s+минимаркет\w*|\bдиректор\s+групп\w*\s+магазин\w*|\bуправляющ\w*\s+пиццери\w*|\bбренд-?шеф\w*|\bоператор\s+по\s+работе\s+с\s+клиент\w*|\bоператор\s+контактн\w*\s+центр\w*|\bспециалист\s+контактн\w*\s+центр\w*|\bспециалист\s+колл?-?центр\w*|\bоператор\s+колл?-?центр\w*|\bконсультант\s+онлайн\s+чат\w*|\bменеджер\s+по\s+продажам\s+в\s+салон\b|\bменеджер\s+входящ\w*\s+продаж\w*|\bагент\s+по\s+недвижим\w*|\bриэлтор\w*|\bпродавец\w*",
        r"\bфинансов\w*\s+директор\w*|\bглавн\w*\s+конструктор\w*|\bархитектор\w*|\bспециалист\s+асу\s+тп\b|\bасутп\b|\bkubernetes\b|\bинженер\s+сетевой\s+безопасност\w*|\bдиректор\s+по\s+проектировани\w*\s+и\s+строительств\w*|\bменеджер\s+по\s+офлайн-?продвижени\w*",
    ]

    def __init__(self, settings: Settings):
        self.settings = settings
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 "
                    "(KHTML, like Gecko) "
                    "Chrome/128.0.0.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
            }
        )
        patterns = list(self.HARD_TITLE_EXCLUDES) + list(getattr(settings, "prefilter_title_skip", []))
        self._compiled_title_excludes = [re.compile(p, re.IGNORECASE) for p in patterns if p.strip()]
        self._last_title_excluded = 0
        self._last_dedup_merged = 0
        self._last_early_stops = 0

    def _sleep(self) -> None:
        delay_min = float(self.settings.search.get("request_delay_min", 0.35))
        delay_max = float(self.settings.search.get("request_delay_max", 0.85))
        if delay_max < delay_min:
            delay_max = delay_min
        time.sleep(random.uniform(delay_min, delay_max))

    @classmethod
    def _normalize_hh_host(cls, url: str) -> str:
        if not url:
            return cls.BASE_URL
        return re.sub(r"^https?://[a-z0-9-]+\.hh\.ru", cls.BASE_URL, url.strip(), flags=re.IGNORECASE)

    def _get_timeout(self) -> tuple[float, float]:
        connect_t = float(self.settings.search.get("connect_timeout", 4.0))
        read_t = float(self.settings.search.get("read_timeout", 10.0))
        return (connect_t, read_t)

    def _request(self, url: str, params: dict[str, Any] | None = None) -> requests.Response:
        retries = max(1, int(self.settings.search.get("max_retries", 2)))
        current_url = self._normalize_hh_host(url)
        timeout = self._get_timeout()
        last_exc: Exception | None = None
        last_status: int | None = None

        for attempt in range(1, retries + 1):
            try:
                response = self.session.get(
                    current_url,
                    params=params,
                    timeout=timeout,
                    allow_redirects=True,
                )
                final_url = str(response.url or current_url)
                final_norm = self._normalize_hh_host(final_url)
                if final_norm != final_url:
                    response.url = final_norm
                last_status = response.status_code
                last_exc = None

                # A redirect to an authentication page is not a vacancy/search result.
                final_path = (urlparse(str(response.url or current_url)).path or "").casefold()
                if re.search(r"/(?:account/login|login|auth)(?:/|$)", final_path):
                    raise HHPageStructureError(
                        f"HH.ru перенаправил запрос на страницу входа: {response.url}"
                    )

                if response.status_code == 429 or response.status_code >= 500:
                    if attempt < retries:
                        retry_after = response.headers.get("Retry-After", "")
                        try:
                            wait_seconds = min(30.0, max(0.0, float(retry_after)))
                        except (TypeError, ValueError):
                            wait_seconds = (
                                min(30.0, 5.0 * attempt)
                                if response.status_code == 429
                                else min(10.0, 1.5 * attempt)
                            )
                        logging.warning(
                            "Временная ошибка HH.ru HTTP %s (%s/%s). Повтор через %.1f сек.",
                            response.status_code,
                            attempt,
                            retries,
                            wait_seconds,
                        )
                        time.sleep(wait_seconds)
                        continue
                    raise RuntimeError(
                        f"HH.ru вернул HTTP {response.status_code} после {retries} попыток: {response.url}"
                    )

                if response.status_code >= 400:
                    raise RuntimeError(
                        f"HH.ru вернул HTTP {response.status_code}: {response.url}"
                    )

                return response

            except HHPageStructureError:
                raise
            except requests.RequestException as exc:
                last_exc = exc
                logging.warning(
                    "Сетевая ошибка HH.ru (%s/%s) для %s: %s",
                    attempt,
                    retries,
                    current_url,
                    exc,
                )
                if attempt < retries:
                    time.sleep(min(10.0, 1.5 * attempt))

        if last_exc is not None:
            raise RuntimeError(
                f"Не удалось выполнить запрос к {current_url} после {retries} попыток: {last_exc}"
            ) from last_exc
        if last_status is not None:
            raise RuntimeError(
                f"HH.ru не вернул успешный ответ (последний HTTP-статус: {last_status}): {current_url}"
            )
        raise RuntimeError(f"Не удалось выполнить запрос к {current_url}")

    @staticmethod
    def _extract_vacancy_id(link: str) -> str | None:
        match = re.search(r"/vacancy/(\d+)", link or "")
        return match.group(1) if match else None

    @staticmethod
    def _clean_text(value: str) -> str:
        text = str(value or "").replace("\u200b", " ").replace("\xa0", " ")
        return re.sub(r"\s+", " ", text).strip()

    @classmethod
    def _extract_city_from_area(cls, raw_area: str) -> str:
        cleaned = cls._clean_text(raw_area)
        if not cleaned:
            return ""
        first_part = re.split(r"[,;/|]", cleaned, maxsplit=1)[0].strip()
        first_part = re.sub(r"\s*\([^)]*\)\s*$", "", first_part).strip()
        first_part = re.sub(
            r"^(?:пос[её]лок\s+городского\s+типа|пгт|р\.?\s*п\.?|пос[её]лок|пос\.|г\.|город|д\.|деревня|с\.|село)\s+",
            "",
            first_part,
            flags=re.IGNORECASE,
        )
        return first_part.strip(" .")

    @classmethod
    def _normalize_dedup_key(cls, vacancy: dict[str, Any]) -> str:
        company = cls._clean_text(str(vacancy.get("company") or "")).lower()
        company = re.sub(r"\b(ооо|ао|зао|пао|ип|нко|ано|фгуп|гбу)\b", "", company)
        company = re.sub(r"[^a-zа-яё0-9]+", " ", company).strip()

        title = cls._clean_text(str(vacancy.get("title") or "")).lower()
        title = re.sub(r"\([^)]*\)", " ", title)
        title = re.sub(r"\b(в|на|по|г\.?|город)\s+[a-zа-яё-]+$", "", title).strip()
        title = re.sub(r"[^a-zа-яё0-9]+", " ", title).strip()

        city = cls._extract_city_from_area(str(vacancy.get("area") or "")).lower()
        city = re.sub(r"[^a-zа-яё0-9]+", " ", city).strip()

        if not company and not title:
            return f"id:{vacancy.get('vacancy_id', '')}"
        return f"{company}|{title}|{city}"

    def _extract_salary(
        self, container: Any
    ) -> tuple[str, int | None, int | None, str, bool | None]:
        if container is None:
            return "", None, None, "", None

        text = self._clean_text(container.get_text(" ", strip=True))
        if not text:
            return "", None, None, "", None

        currency_match = re.search(r"(₽|руб\.?|RUB|USD|\$|EUR|€)", text, re.IGNORECASE)
        currency = currency_match.group(1) if currency_match else ""

        gross: bool | None = None
        if re.search(r"до\s+вычета\s+налогов|gross", text, re.IGNORECASE):
            gross = True
        elif re.search(r"на\s+руки|net", text, re.IGNORECASE):
            gross = False

        raw_numbers = re.findall(r"\d[\d\s]*(?:[.,]\d+)?", text)
        numbers: list[int] = []
        for raw_num in raw_numbers:
            digits_only = re.sub(r"[\s,]", "", raw_num).split(".")[0]
            if digits_only.isdigit():
                numbers.append(int(digits_only))

        salary_from: int | None = None
        salary_to: int | None = None

        has_from = bool(re.search(r"\bот\b", text, re.IGNORECASE))
        has_to = bool(re.search(r"\bдо\b", text, re.IGNORECASE))

        if has_from and numbers:
            salary_from = numbers[0]
        if has_to and len(numbers) >= 2:
            salary_to = numbers[-1]
        elif has_to and numbers and not has_from:
            salary_to = numbers[0]
        if salary_from is None and salary_to is None and len(numbers) == 1:
            salary_from = numbers[0]

        return text, salary_from, salary_to, currency, gross

    def _is_title_excluded(self, title: str) -> bool:
        normalized = self._clean_text(title).lower()
        if not normalized:
            return True
        return any(pattern.search(normalized) for pattern in self._compiled_title_excludes)

    @classmethod
    def _raise_if_blocked_page(cls, soup: BeautifulSoup, page_kind: str) -> None:
        page_text = cls._clean_text(soup.get_text(" ", strip=True)).casefold()
        blocked_markers = (
            "подтвердите, что вы не робот",
            "captcha challenge",
            "are you a robot",
            "robot check",
        )
        matched = next((marker for marker in blocked_markers if marker in page_text), None)
        captcha_element = (
            soup.find(attrs={"id": re.compile(r"captcha", re.IGNORECASE)})
            or soup.find(attrs={"class": re.compile(r"captcha", re.IGNORECASE)})
        )
        if matched or captcha_element:
            marker = matched or "captcha element"
            raise HHPageStructureError(
                f"HH.ru вернул страницу проверки/ограничения вместо страницы {page_kind} "
                f"(маркер: {marker})."
            )

    @classmethod
    def _is_explicit_empty_search_page(cls, soup: BeautifulSoup) -> bool:
        page_text = cls._clean_text(soup.get_text(" ", strip=True)).casefold()
        empty_markers = (
            "по вашему запросу ничего не найдено",
            "ничего не найдено",
            "вакансий не найдено",
            "нет вакансий по вашему запросу",
            "мы не нашли вакансии по вашему запросу",
        )
        return any(marker in page_text for marker in empty_markers)

    def _parse_search_page(self, html: str, source_query: str) -> tuple[list[dict[str, Any]], int, int]:
        soup = BeautifulSoup(html, "html.parser")
        self._raise_if_blocked_page(soup, "поиска")
        # HH periodically changes data-qa attributes. Prefer the canonical selector,
        # but fall back to vacancy links inside recognizable result-card containers.
        cards = soup.select("a[data-qa='serp-item__title']")
        if not cards:
            candidates = soup.select(
                "[data-qa='vacancy-serp__vacancy'] a[href*='/vacancy/'], "
                "article a[href*='/vacancy/']"
            )
            seen_hrefs: set[str] = set()
            cards = []
            for candidate in candidates:
                href = (candidate.get("href") or "").strip()
                if href and href not in seen_hrefs:
                    seen_hrefs.add(href)
                    cards.append(candidate)
        if not cards:
            if self._is_explicit_empty_search_page(soup):
                return [], 0, 0
            raise HHPageStructureError(
                "На странице поиска HH.ru не найдены карточки вакансий "
                "и не обнаружено явного сообщения об отсутствии результатов. "
                "Возможно, изменилась HTML-разметка."
            )

        vacancies: list[dict[str, Any]] = []
        excluded_on_page = 0
        raw_cards_count = len(cards)
        valid_vacancy_links = 0

        for card in cards:
            raw_href = (card.get("href") or "").strip()
            link = self._normalize_hh_host(urljoin(self.BASE_URL, raw_href)) if raw_href else ""

            vacancy_id = self._extract_vacancy_id(link)
            if not vacancy_id:
                continue
            valid_vacancy_links += 1

            title = self._clean_text(card.get_text(" ", strip=True))
            if self._is_title_excluded(title):
                excluded_on_page += 1
                continue

            card_container = card.find_parent(attrs={"data-qa": "vacancy-serp__vacancy"})
            if card_container is None:
                card_container = card.find_parent("article") or card.find_parent("div")

            salary_container = None
            experience_container = None
            area_container = None
            company_container = None
            if card_container:
                salary_container = card_container.select_one("[data-qa='vacancy-serp__vacancy-compensation']")
                experience_container = card_container.select_one("[data-qa='vacancy-serp__vacancy-work-experience']")
                area_container = card_container.select_one("[data-qa='vacancy-serp__vacancy-address']")
                company_container = card_container.select_one("[data-qa='vacancy-serp__vacancy-employer-text'], [data-qa='vacancy-serp__vacancy-employer']")

            salary_text, salary_from, salary_to, currency, gross = self._extract_salary(salary_container)
            experience = self._clean_text(experience_container.get_text(" ", strip=True)) if experience_container else ""
            raw_area = self._clean_text(area_container.get_text(" ", strip=True)) if area_container else ""
            city = self._extract_city_from_area(raw_area)
            company = self._clean_text(company_container.get_text(" ", strip=True)) if company_container else ""

            vacancies.append(
                {
                    "vacancy_id": vacancy_id,
                    "title": title,
                    "company": company,
                    "salary": salary_text,
                    "salary_from": salary_from,
                    "salary_to": salary_to,
                    "salary_currency": currency,
                    "salary_gross": gross,
                    "area": city or raw_area,
                    "raw_area": raw_area,
                    "city": city,
                    "experience": experience,
                    "employment": "",
                    "schedule": "",
                    "published_at": "",
                    "url": link,
                    "source_queries": [source_query],
                    "raw_text": "",
                }
            )

        if raw_cards_count and valid_vacancy_links == 0:
            raise HHPageStructureError(
                "HH.ru вернул элементы заголовков поиска, но ни один из них "
                "не содержит распознаваемую ссылку /vacancy/<id>. "
                "Возможно, изменилась HTML-разметка."
            )

        return vacancies, excluded_on_page, raw_cards_count

    def _extract_field_by_label(self, soup: BeautifulSoup, label_pattern: str) -> str:
        label_re = re.compile(rf"^{label_pattern}\s*:?[\s]*$", re.IGNORECASE)
        inline_re = re.compile(rf"^{label_pattern}\s*:\s*(.+)$", re.IGNORECASE)
        for label in soup.find_all(string=re.compile(label_pattern, re.IGNORECASE)):
            label_text = self._clean_text(str(label))
            inline_match = inline_re.match(label_text)
            if inline_match:
                return self._clean_text(inline_match.group(1))

            # Prefer the smallest containing row; do not read a large parent
            # that may include unrelated vacancy metadata.
            for parent in label.parents:
                if getattr(parent, "name", None) not in ("p", "li", "div", "span", "dd"):
                    continue
                parent_text = self._clean_text(parent.get_text(" ", strip=True))
                if parent_text and len(parent_text) <= 240:
                    remainder = self._clean_text(
                        re.sub(rf"^{label_pattern}\s*:?\s*", "", parent_text, flags=re.IGNORECASE)
                    )
                    if remainder:
                        return remainder
                if parent.name in ("p", "li", "dd"):
                    break

            # Some layouts put the value in the next sibling instead.
            sibling = label.next_sibling
            while sibling is not None:
                sibling_text = self._clean_text(
                    sibling.get_text(" ", strip=True) if hasattr(sibling, "get_text") else str(sibling)
                )
                if sibling_text:
                    return sibling_text.lstrip(": ").strip()
                sibling = sibling.next_sibling
        return ""

    def _extract_published_at(self, soup: BeautifulSoup) -> str:
        # A generic <time> may describe a shift or another event. Only inspect
        # the time element itself and its small, local metadata container.
        for time_tag in soup.find_all("time"):
            context = time_tag.parent
            for _ in range(2):
                if context is None or getattr(context, "name", None) in ("body", "html"):
                    break
                context_text = self._clean_text(context.get_text(" ", strip=True))
                data_qa = str(context.get("data-qa") or "")
                if (
                    re.search(r"publish|publication|published", data_qa, re.IGNORECASE)
                    or re.search(r"опублик", context_text, re.IGNORECASE)
                ):
                    value = time_tag.get("datetime") or time_tag.get_text(" ", strip=True)
                    cleaned = self._clean_text(str(value or ""))
                    if cleaned:
                        return cleaned
                context = context.parent

        text = self._clean_text(soup.get_text(" ", strip=True))
        match = re.search(
            r"(?:Опубликована|Опубликовано)\\s*:?\\s*(\\d{1,2}\\s+\\w+\\s+\\d{4})",
            text,
            re.IGNORECASE,
        )
        return match.group(1) if match else ""

    def _extract_description(self, soup: BeautifulSoup) -> str:
        desc = soup.select_one("[data-qa='vacancy-description']")
        if not desc:
            return ""
        raw = desc.get_text("\n", strip=True)
        lines = [self._clean_text(line) for line in raw.splitlines()]
        return "\n".join(line for line in lines if line)

    def _extract_vacancy_area(self, soup: BeautifulSoup) -> str:
        loc_el = soup.select_one("[data-qa='vacancy-view-location']")
        if loc_el:
            txt = self._clean_text(loc_el.get_text(" ", strip=True))
            if txt:
                return txt

        addr_el = soup.select_one("[data-qa='vacancy-view-raw-address']")
        if addr_el:
            txt = self._clean_text(addr_el.get_text(" ", strip=True))
            if txt:
                return txt
        return ""

    def _parse_vacancy_page(self, html: str) -> dict[str, Any]:
        soup = BeautifulSoup(html, "html.parser")
        self._raise_if_blocked_page(soup, "карточки вакансии")

        title_el = soup.select_one("[data-qa='vacancy-title']")
        supporting_markers = (
            soup.select_one("[data-qa='vacancy-description']"),
            soup.select_one("[data-qa='vacancy-company-name']"),
            soup.select_one("[data-qa='vacancy-salary']"),
            soup.select_one("[data-qa='vacancy-experience']"),
            soup.select_one("[data-qa='vacancy-view-location']"),
            soup.select_one("[data-qa='vacancy-view-raw-address']"),
        )
        # A random/service page can contain generic fragments. Require a title
        # plus at least one independent vacancy-specific field.
        if title_el is None or not any(supporting_markers):
            raise HHPageStructureError(
                "Страница HH.ru не содержит достаточного набора элементов карточки вакансии "
                "(не найден заголовок или подтверждающие поля). "
                "Возможно, изменилась HTML-разметка или вместо вакансии получена служебная страница."
            )

        company_el = soup.select_one("[data-qa='vacancy-company-name']")
        company = self._clean_text(company_el.get_text(" ", strip=True)) if company_el else ""

        raw_area = self._extract_vacancy_area(soup)
        city = self._extract_city_from_area(raw_area)

        salary_el = soup.select_one("[data-qa='vacancy-salary']")
        salary_text, salary_from, salary_to, currency, gross = self._extract_salary(salary_el)

        exp_el = soup.select_one("[data-qa='vacancy-experience']")
        experience = self._clean_text(exp_el.get_text(" ", strip=True)) if exp_el else ""

        employment = self._extract_field_by_label(soup, r"Занятость")
        schedule = self._extract_field_by_label(soup, r"(?:График\s+работы|Формат\s+работы)")

        return {
            "company": company,
            "salary": salary_text,
            "salary_from": salary_from,
            "salary_to": salary_to,
            "salary_currency": currency,
            "salary_gross": gross,
            "area": city or raw_area,
            "raw_area": raw_area,
            "city": city,
            "experience": experience,
            "employment": employment,
            "schedule": schedule,
            "published_at": self._extract_published_at(soup),
            "raw_text": self._extract_description(soup),
        }

    def _load_vacancy_details(self, vacancy: dict[str, Any]) -> dict[str, Any]:
        clean_url = self._normalize_hh_host(vacancy["url"])
        response = self._request(clean_url)
        details = self._parse_vacancy_page(response.text)
        merged = {**vacancy, "url": clean_url, "details_loaded": 1}
        for key, val in details.items():
            if val not in ("", None):
                merged[key] = val
        return merged

    def search_query(self, query: str) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        url = f"{self.BASE_URL}/search/vacancy"
        excluded_total = 0
        max_pages = int(self.settings.search.get("pages", 2))
        per_page = int(self.settings.search.get("per_page", 50))
        area_param = self.settings.search.get("area_id", "113")

        for page in range(max_pages):
            params: dict[str, Any] = {
                "text": query,
                "per_page": per_page,
                "page": page,
            }
            if area_param:
                params["area"] = area_param
            if self.settings.search.get("experience"):
                params["experience"] = self.settings.search.get("experience")
            if self.settings.search.get("schedule"):
                params["schedule"] = self.settings.search.get("schedule")

            t_page_start = time.monotonic()
            response = self._request(url, params=params)
            page_results, excluded_on_page, raw_cards_count = self._parse_search_page(
                response.text, source_query=query
            )
            page_elapsed = time.monotonic() - t_page_start

            logging.info(
                "Поиск: '%s' | страница %s | карточек=%s | отсеяно_заг=%s | оставлено=%s | %.2f сек",
                query,
                page,
                raw_cards_count,
                excluded_on_page,
                len(page_results),
                page_elapsed,
            )

            if raw_cards_count == 0:
                logging.info("Карточек больше нет на странице %s по запросу '%s'", page, query)
                break

            excluded_total += excluded_on_page
            results.extend(page_results)

            if page > 0 and raw_cards_count > 0 and (excluded_on_page / raw_cards_count) >= 0.75:
                self._last_early_stops += 1
                logging.info(
                    "Ранний стоп пагинации по запросу '%s' на странице %s: отсеяно %s/%s карточек.",
                    query,
                    page,
                    excluded_on_page,
                    raw_cards_count,
                )
                break

            if page < max_pages - 1:
                self._sleep()

        self._last_title_excluded += excluded_total
        return results

    def collect_queries(self) -> list[str]:
        if self.settings.queries:
            return list(self.settings.queries)
        search_queries = self.settings.search.get("queries")
        if isinstance(search_queries, list) and search_queries:
            return [self._clean_text(str(q)) for q in search_queries if self._clean_text(str(q))]
        seen: set[str] = set()
        ordered: list[str] = []
        for profile in self.settings.profiles:
            for q in profile.get("queries", []):
                q_clean = self._clean_text(str(q))
                if q_clean and q_clean.lower() not in seen:
                    seen.add(q_clean.lower())
                    ordered.append(q_clean)
        return ordered

    def _deduplicate_vacancies(self, vacancies: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
        deduped: list[dict[str, Any]] = []
        key_to_idx: dict[str, int] = {}
        merged_count = 0

        for item in vacancies:
            key = self._normalize_dedup_key(item)
            if key not in key_to_idx:
                copy_item = {**item, "duplicate_ids": [], "duplicate_count": 0}
                key_to_idx[key] = len(deduped)
                deduped.append(copy_item)
            else:
                merged_count += 1
                target = deduped[key_to_idx[key]]
                dup_id = str(item.get("vacancy_id") or "")
                if dup_id and dup_id != str(target.get("vacancy_id") or ""):
                    dup_list = target.setdefault("duplicate_ids", [])
                    if dup_id not in dup_list:
                        dup_list.append(dup_id)
                target["duplicate_count"] = len(target.get("duplicate_ids", []))
                for q in item.get("source_queries", []):
                    if q not in target.setdefault("source_queries", []):
                        target["source_queries"].append(q)

        return deduped, merged_count

    def search_all_with_stats(
        self,
        skip_ids: set[str] | None = None,
        queued_candidates: list[dict[str, Any]] | None = None,
        on_discovered: Callable[[list[dict[str, Any]]], Any] | None = None,
        ranker: Callable[[dict[str, Any]], Any] | None = None,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        skip_ids = skip_ids or set()
        queries = self.collect_queries()
        if not queries:
            raise ValueError("Не найдено ни одного поискового запроса в профилях.")

        self._last_title_excluded = 0
        self._last_dedup_merged = 0
        self._last_early_stops = 0

        t_search_start = time.monotonic()
        vacancies_by_id: dict[str, dict[str, Any]] = {}

        failed_queries: list[dict[str, str]] = []
        for query_index, query in enumerate(queries):
            try:
                found = self.search_query(query)
            except Exception as exc:
                failed_queries.append({"query": query, "error": str(exc)})
                logging.exception("Поисковый запрос пропущен из-за ошибки: '%s'", query)
                found = []

            for item in found:
                vid = item["vacancy_id"]
                if vid not in vacancies_by_id:
                    vacancies_by_id[vid] = item
                else:
                    existing_q = vacancies_by_id[vid].setdefault("source_queries", [])
                    if query not in existing_q:
                        existing_q.append(query)

            if query_index < len(queries) - 1:
                self._sleep()

        # Rehydrate deferred candidates from the persistent queue, even when
        # they no longer appear in the current HH result pages.
        for queued in queued_candidates or []:
            queued_id = str(queued.get("vacancy_id") or "")
            if queued_id and queued_id not in vacancies_by_id:
                vacancies_by_id[queued_id] = dict(queued)

        raw_unique = list(vacancies_by_id.values())
        vacancies, merged_count = self._deduplicate_vacancies(raw_unique)
        self._last_dedup_merged = merged_count
        search_elapsed = time.monotonic() - t_search_start

        logging.info(
            "Уникальных вакансий после предфильтра и дедупликации: %s (отсеяно по заголовку: %s, схлопнуто дублей: %s, ранних стопов: %s, %.1f сек)",
            len(vacancies),
            self._last_title_excluded,
            self._last_dedup_merged,
            self._last_early_stops,
            search_elapsed,
        )

        to_load = [v for v in vacancies if v["vacancy_id"] not in skip_ids]
        skipped_count = len(vacancies) - len(to_load)
        if ranker is not None:
            def _rank(item: dict[str, Any]) -> float:
                try:
                    ranked = ranker(item)
                    if isinstance(ranked, dict):
                        ranked = ranked.get("total_score", ranked.get("score", 0.0))
                    value = float(ranked or 0.0)
                    item["_queue_score"] = value
                    return value
                except Exception:
                    logging.exception("Не удалось предварительно оценить вакансию %s", item.get("vacancy_id"))
                    item["_queue_score"] = 0.0
                    return 0.0
            to_load.sort(
                key=lambda item: (_rank(item), len(item.get("source_queries") or [])),
                reverse=True,
            )
        # Persist every discovered card after provisional ranking and before
        # applying the detail-loading limit or making detail requests.
        if on_discovered is not None:
            undiscovered = [
                item for item in vacancies
                if str(item.get("vacancy_id") or "") not in skip_ids
            ]
            on_discovered(undiscovered)
        if skipped_count:
            logging.info("Пропущено уже загруженных ранее вакансий: %s", skipped_count)

        max_cards_per_run = int(self.settings.search.get("max_cards_per_run", 150))
        deferred_count = 0
        deferred_vacancies: list[dict[str, Any]] = []
        if max_cards_per_run > 0 and len(to_load) > max_cards_per_run:
            deferred_count = len(to_load) - max_cards_per_run
            deferred_vacancies = to_load[max_cards_per_run:]
            logging.warning(
                "Лимит карточек за прогон: %s. Отложено в постоянную очередь: %s",
                max_cards_per_run,
                deferred_count,
            )
            to_load = to_load[:max_cards_per_run]

        t_load_start = time.monotonic()
        loaded_vacancies: list[dict[str, Any]] = []
        detail_failures: list[dict[str, str]] = []
        total_to_load = len(to_load)
        for idx, vacancy in enumerate(to_load, start=1):
            t_card_start = time.monotonic()
            try:
                enriched = self._load_vacancy_details(vacancy)
                card_elapsed = time.monotonic() - t_card_start
                logging.info(
                    "Загрузка карточки %s/%s: %s | город=%s | %.2f сек",
                    idx,
                    total_to_load,
                    enriched.get("title", ""),
                    enriched.get("city") or enriched.get("area") or "не указан",
                    card_elapsed,
                )
                loaded_vacancies.append(enriched)
            except Exception as exc:
                card_elapsed = time.monotonic() - t_card_start
                logging.exception("Ошибка при загрузке карточки %s (%.2f сек)", vacancy["url"], card_elapsed)
                detail_failures.append({
                    "vacancy_id": str(vacancy.get("vacancy_id") or ""),
                    "url": str(vacancy.get("url") or ""),
                    "error": str(exc),
                })
                loaded_vacancies.append(vacancy)
            if idx < total_to_load:
                self._sleep()
        load_elapsed = time.monotonic() - t_load_start

        stats = {
            "query_count": len(queries),
            "failed_query_count": len(failed_queries),
            "failed_queries": failed_queries,
            "unique_total": len(vacancies),
            "title_excluded": self._last_title_excluded,
            "dedup_merged": self._last_dedup_merged,
            "early_stops": self._last_early_stops,
            "skipped_existing": skipped_count,
            "deferred_count": deferred_count,
            "deferred_vacancies": deferred_vacancies,
            "queued_candidates_count": len(queued_candidates or []),
            "max_cards_per_run": max_cards_per_run,
            "loaded_count": len(loaded_vacancies),
            "detail_failed_count": len(detail_failures),
            "detail_failures": detail_failures,
            "search_elapsed": search_elapsed,
            "load_elapsed": load_elapsed,
        }
        return loaded_vacancies, stats

    def search_all(self, skip_ids: set[str] | None = None) -> list[dict[str, Any]]:
        loaded, _ = self.search_all_with_stats(skip_ids=skip_ids)
        return loaded