"""Сервис официальных курсов валют НБКР с локальным кешированием и фиксацией даты обращения."""

import json
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import Any

import requests


DEFAULT_RATES_PATH = Path(__file__).resolve().parent / "data" / "exchange_rates.json"
NBKR_DAILY_URL = "https://www.nbkr.kg/XML/daily.xml"
NBKR_WEEKLY_URL = "https://www.nbkr.kg/XML/weekly.xml"
NBKR_SOURCE_NAME = "НБКР (Национальный банк Кыргызской Республики)"
DEFAULT_RATES_TIMEOUT = 5


class ExchangeRateService:
    """
    Загружает официальные курсы валют к KGS с сайта НБКР (daily.xml и weekly.xml),
    сохраняет локальный кеш с датой обращения и безопасно деградирует при недоступности сети.
    """

    def __init__(
        self,
        cache_path: str | Path = DEFAULT_RATES_PATH,
        timeout: int = DEFAULT_RATES_TIMEOUT,
    ):
        self.cache_path = Path(cache_path)
        self.timeout = timeout
        self.last_error: str | None = None
        self._memory_payload: dict[str, Any] | None = None

    @staticmethod
    def parse_nbkr_xml(xml_content: bytes | str) -> tuple[dict[str, float], str]:
        """Разбирает XML-ленту НБКР и возвращает (словарь курсов за 1 единицу в KGS, дата курсов)."""
        if not xml_content:
            return {}, ""
        try:
            root = ET.fromstring(xml_content)
        except ET.ParseError:
            return {}, ""

        rate_date = str(root.attrib.get("Date") or "").strip()
        rates: dict[str, float] = {}

        for node in root.findall("Currency"):
            code = str(node.attrib.get("ISOCode") or "").strip().upper()
            raw_nominal = (node.findtext("Nominal") or "1").strip().replace(",", ".")
            raw_value = (node.findtext("Value") or "").strip().replace(",", ".")
            if not code or not raw_value:
                continue
            try:
                nominal = float(raw_nominal)
                value = float(raw_value)
                if nominal > 0 and value > 0:
                    rates[code] = round(value / nominal, 6)
            except ValueError:
                continue

        return rates, rate_date

    def _download_xml(self, url: str) -> bytes | None:
        """Безопасно загружает XML-документ с официального сервера НБКР."""
        try:
            resp = requests.get(
                url,
                timeout=self.timeout,
                headers={"User-Agent": "DevJobParser/1.0 (NBKR-Rates)"},
            )
            if resp.status_code == 200:
                return resp.content
            self.last_error = f"НБКР: HTTP {resp.status_code} ({url})"
        except requests.exceptions.Timeout:
            self.last_error = f"НБКР: превышено время ожидания ({self.timeout} с)"
        except requests.exceptions.RequestException as err:
            self.last_error = f"НБКР: сайт курсов валют недоступен ({err})"
        return None

    def save_cache(self, payload: dict[str, Any]) -> bool:
        """Сохраняет курсы и дату обращения в локальный JSON-файл."""
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with self.cache_path.open("w", encoding="utf-8") as file:
                json.dump(payload, file, ensure_ascii=False, indent=2)
            return True
        except OSError as err:
            self.last_error = f"Ошибка сохранения кеша курсов ({self.cache_path}): {err}"
            return False

    def load_cached_rates(self) -> dict[str, Any] | None:
        """Загружает ранее сохранённые курсы валют из локального JSON-файла."""
        if not self.cache_path.exists():
            return None
        try:
            with self.cache_path.open("r", encoding="utf-8") as file:
                data = json.load(file)
        except (OSError, json.JSONDecodeError):
            return None

        if not isinstance(data, dict):
            return None
        rates = data.get("rates_to_kgs")
        if not isinstance(rates, dict) or len(rates) < 2:
            return None

        normalized: dict[str, float] = {"KGS": 1.0}
        for code, val in rates.items():
            try:
                num = float(val)
                if num > 0:
                    normalized[str(code).upper()] = num
            except (TypeError, ValueError):
                continue

        if len(normalized) < 2:
            return None

        return {
            "available": True,
            "status": "cached",
            "source": str(data.get("source") or NBKR_SOURCE_NAME),
            "source_urls": data.get("source_urls") or [NBKR_DAILY_URL, NBKR_WEEKLY_URL],
            "base_currency": "KGS",
            "rate_date": str(data.get("rate_date") or ""),
            "fetched_at": str(data.get("fetched_at") or ""),
            "rates_to_kgs": normalized,
        }

    def fetch_live_rates(self) -> dict[str, Any] | None:
        """Загружает актуальные курсы из daily.xml и weekly.xml НБКР и обновляет локальный кеш."""
        self.last_error = None
        combined: dict[str, float] = {"KGS": 1.0}
        rate_date = ""

        # Сначала weekly.xml (UZS, BYN, UAH и др.), затем daily.xml (более свежие USD, EUR, RUB, KZT)
        weekly_xml = self._download_xml(NBKR_WEEKLY_URL)
        if weekly_xml:
            w_rates, w_date = self.parse_nbkr_xml(weekly_xml)
            combined.update(w_rates)
            if w_date:
                rate_date = w_date

        daily_xml = self._download_xml(NBKR_DAILY_URL)
        if daily_xml:
            d_rates, d_date = self.parse_nbkr_xml(daily_xml)
            combined.update(d_rates)
            if d_date:
                rate_date = d_date

        if len(combined) < 2:
            return None

        fetched_at = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
        payload = {
            "available": True,
            "status": "live",
            "source": NBKR_SOURCE_NAME,
            "source_urls": [NBKR_DAILY_URL, NBKR_WEEKLY_URL],
            "base_currency": "KGS",
            "rate_date": rate_date,
            "fetched_at": fetched_at,
            "rates_to_kgs": combined,
        }
        self.save_cache(payload)
        self._memory_payload = payload
        return payload

    def get_rates(self, allow_network: bool = True, force_refresh: bool = False) -> dict[str, Any]:
        """
        Возвращает курсы валют с приоритетом:
        1) актуальные онлайн-курсы НБКР (если allow_network=True);
        2) локальный кеш data/exchange_rates.json с датой обращения;
        3) статус available=False (при недоступности сети и отсутствии локального кеша).
        """
        if self._memory_payload and not force_refresh:
            return self._memory_payload

        if allow_network:
            live = self.fetch_live_rates()
            if live is not None:
                return live

        cached = self.load_cached_rates()
        if cached is not None:
            self._memory_payload = cached
            return cached

        return {
            "available": False,
            "status": "unavailable",
            "source": NBKR_SOURCE_NAME,
            "source_urls": [NBKR_DAILY_URL, NBKR_WEEKLY_URL],
            "base_currency": "KGS",
            "rate_date": "",
            "fetched_at": "",
            "rates_to_kgs": {},
            "error": self.last_error or "Курсы валют НБКР недоступны (нет сети и локального кеша).",
        }

    @staticmethod
    def convert_to_kgs(
        amount: float | None,
        currency: str,
        rates_to_kgs: dict[str, float] | None,
    ) -> float | None:
        """Конвертирует сумму из указанной валюты в базовую валюту KGS."""
        if amount is None or not rates_to_kgs:
            return None
        rate = rates_to_kgs.get((currency or "").upper())
        if rate is None or rate <= 0:
            return None
        return amount * rate

    @staticmethod
    def convert_amount(
        amount: float | None,
        from_currency: str,
        to_currency: str,
        rates_to_kgs: dict[str, float] | None,
    ) -> float | None:
        """Конвертирует сумму между двумя валютами через базовую валюту KGS."""
        if amount is None:
            return None
        src = (from_currency or "").upper()
        dst = (to_currency or "").upper()
        if src == dst:
            return float(amount)
        if not rates_to_kgs:
            return None
        src_rate = rates_to_kgs.get(src)
        dst_rate = rates_to_kgs.get(dst)
        if not src_rate or not dst_rate or src_rate <= 0 or dst_rate <= 0:
            return None
        return (amount * src_rate) / dst_rate
