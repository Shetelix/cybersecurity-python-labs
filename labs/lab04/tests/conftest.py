"""Спільні фікстури тестів ЛР №4."""

import copy
import json
from pathlib import Path
from typing import Any

import pytest

SAMPLE_PATH = Path(__file__).resolve().parents[1] / "data" / "nvd_sample.json"
SAMPLE_CVE = "CVE-2099-10001"


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch):
    """Прибрати успадкований ключ і заборонити справжні запити Requests."""
    monkeypatch.delenv("NVD_API_KEY", raising=False)
    monkeypatch.delattr("requests.sessions.Session.request")


@pytest.fixture(scope="session")
def _sample_original() -> dict[str, Any]:
    """Прочитати синтетичну відповідь один раз за сесію."""
    return json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))


@pytest.fixture
def sample(_sample_original) -> dict[str, Any]:
    """Глибока копія синтетичної відповіді для кожного тесту."""
    return copy.deepcopy(_sample_original)


def cve_of(payload: dict[str, Any]) -> dict[str, Any]:
    """Повернути об'єкт cve з відповіді."""
    return payload["vulnerabilities"][0]["cve"]


def cvss_of(payload: dict[str, Any], index: int = 0) -> dict[str, Any]:
    """Повернути cvssData оцінки з указаним індексом."""
    return cve_of(payload)["metrics"]["cvssMetricV31"][index]["cvssData"]
