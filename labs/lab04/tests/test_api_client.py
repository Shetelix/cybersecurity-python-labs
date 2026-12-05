"""Тести HTTP-клієнта з підміною requests.get."""

from unittest.mock import Mock

import pytest
import requests

from labs.lab04 import api_client

URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"
CVE = "CVE-2099-10001"


def fake_response(payload=None, status=200):
    """Створити двійник успішної відповіді Requests."""
    response = Mock(spec=requests.Response)
    response.status_code = status
    response.headers = {"Content-Type": "application/json; charset=utf-8"}
    response.json.return_value = payload
    return response


def test_headers_without_key():
    """Без ключа — лише заголовок Accept."""
    assert api_client.build_headers() == {"Accept": "application/json"}


def test_headers_with_fake_key(monkeypatch):
    """Фіктивний ключ обрізається та йде в apiKey."""
    monkeypatch.setenv("NVD_API_KEY", "  test-key-123  ")
    assert api_client.build_headers() == {
        "Accept": "application/json",
        "apiKey": "test-key-123",
    }


@pytest.mark.parametrize("value", ["", "   "])
def test_blank_key_means_no_key(monkeypatch, value):
    """Порожній ключ не додається."""
    monkeypatch.setenv("NVD_API_KEY", value)
    assert "apiKey" not in api_client.build_headers()


def test_fetch_uses_expected_request(monkeypatch):
    """Перевірка URL, params, headers, timeout, redirects."""
    payload = {"startIndex": 0, "totalResults": 0, "vulnerabilities": []}
    response = fake_response(payload)
    fake_get = Mock(return_value=response)
    monkeypatch.setattr(api_client.requests, "get", fake_get)

    assert api_client.fetch_response(CVE) == payload
    fake_get.assert_called_once_with(
        URL,
        params={"cveId": CVE},
        headers={"Accept": "application/json"},
        timeout=(3.05, 10),
        allow_redirects=False,
    )
    response.raise_for_status.assert_called_once_with()


def test_fetch_sends_key_only_in_header(monkeypatch):
    """Ключ передається лише в заголовку, не в URL."""
    monkeypatch.setenv("NVD_API_KEY", "fake-key")
    fake_get = Mock(return_value=fake_response({"vulnerabilities": []}))
    monkeypatch.setattr(api_client.requests, "get", fake_get)

    api_client.fetch_response(CVE)
    _, kwargs = fake_get.call_args
    assert kwargs["headers"]["apiKey"] == "fake-key"
    assert kwargs["params"] == {"cveId": CVE}
    assert fake_get.call_args.args == (URL,)


@pytest.mark.parametrize(
    "error",
    [
        requests.exceptions.ConnectTimeout("timeout"),
        requests.exceptions.ReadTimeout("timeout"),
        requests.exceptions.ConnectionError("no route"),
    ],
)
def test_network_errors_become_api_error(monkeypatch, error):
    """Таймаут і помилка з'єднання стають ApiError."""
    monkeypatch.setattr(api_client.requests, "get", Mock(side_effect=error))
    with pytest.raises(api_client.ApiError):
        api_client.fetch_response(CVE)


@pytest.mark.parametrize("status", [404, 500, 503])
def test_http_error_keeps_status(monkeypatch, status):
    """HTTP-помилка через raise_for_status містить статус."""
    response = fake_response(status=status)
    error_response = Mock(spec=requests.Response)
    error_response.status_code = status
    response.raise_for_status.side_effect = requests.exceptions.HTTPError(
        f"{status} error", response=error_response
    )
    monkeypatch.setattr(
        api_client.requests, "get", Mock(return_value=response)
    )
    with pytest.raises(api_client.ApiError, match=str(status)):
        api_client.fetch_response(CVE)
    response.json.assert_not_called()


@pytest.mark.parametrize("status", [204, 301, 302])
def test_non_200_status_is_rejected(monkeypatch, status):
    """Успішний, але не 200 статус відхиляється."""
    response = fake_response({"vulnerabilities": []}, status=status)
    monkeypatch.setattr(
        api_client.requests, "get", Mock(return_value=response)
    )
    with pytest.raises(api_client.ApiError, match=str(status)):
        api_client.fetch_response(CVE)


def test_invalid_json_becomes_api_error(monkeypatch):
    """Тіло не-JSON стає ApiError."""
    response = fake_response()
    response.json.side_effect = requests.exceptions.JSONDecodeError(
        "Invalid JSON", "{", 1
    )
    monkeypatch.setattr(
        api_client.requests, "get", Mock(return_value=response)
    )
    with pytest.raises(api_client.ApiError):
        api_client.fetch_response(CVE)


def test_real_network_is_blocked():
    """Фікстура autouse блокує справжні запити."""
    with pytest.raises(AttributeError):
        requests.get(URL, params={"cveId": CVE}, timeout=(3.05, 10))
