"""Клієнт NVD CVE API 2.0: заголовки та один GET-запит."""

import os
from typing import Any

import requests

NVD_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"
TIMEOUT = (3.05, 10)
API_KEY_ENV = "NVD_API_KEY"


class ApiError(Exception):
    """Помилка отримання відповіді від NVD (мережа, HTTP, JSON)."""


def build_headers() -> dict[str, str]:
    """Повернути заголовки запиту.

    Завжди містить ``Accept: application/json``. Якщо змінна середовища
    ``NVD_API_KEY`` непорожня (після обрізання пробілів), додається
    заголовок ``apiKey``. Змінна читається під час виклику, а не при
    імпорті модуля.
    """
    headers = {"Accept": "application/json"}
    key = os.getenv(API_KEY_ENV)
    if key is not None and key.strip():
        headers["apiKey"] = key.strip()
    return headers


def fetch_response(cve_id: str) -> Any:
    """Виконати один GET-запит до NVD і повернути декодований JSON.

    Ідентифікатор передається через ``params``, ключ — лише в заголовку.
    Перенаправлення вимкнені, перевірка TLS залишається ввімкненою.
    Семантичну перевірку даних виконує ``analysis.extract_record``.

    Raises:
        ApiError: помилка з'єднання чи таймауту, HTTP-помилка,
            неочікуваний статус або тіло, що не є JSON.

    """
    try:
        response = requests.get(
            NVD_URL,
            params={"cveId": cve_id},
            headers=build_headers(),
            timeout=TIMEOUT,
            allow_redirects=False,
        )
    except requests.exceptions.Timeout as exc:
        raise ApiError("NVD не відповів у межах таймауту") from exc
    except requests.exceptions.ConnectionError as exc:
        raise ApiError("не вдалося з'єднатися з NVD") from exc
    except requests.exceptions.RequestException as exc:
        raise ApiError("помилка під час виконання запиту до NVD") from exc

    try:
        response.raise_for_status()
    except requests.exceptions.HTTPError as exc:
        status = getattr(exc.response, "status_code", None)
        if status is None:
            status = response.status_code
        raise ApiError(f"NVD повернув HTTP-помилку (статус {status})") from exc

    if response.status_code != 200:
        raise ApiError(
            "неочікуваний статус відповіді NVD: "
            f"{response.status_code} (очікувався 200)"
        )

    try:
        return response.json()
    except requests.exceptions.JSONDecodeError as exc:
        raise ApiError("відповідь NVD не є коректним JSON") from exc
