"""Перевірка відповіді NVD, вибір оцінки CVSS v3.1 і правило варіанта."""

import math
from typing import Any

# Допустимі значення полів cvssData (CVSS v3.1), розділ 2.2 методички.
ALLOWED_VALUES: dict[str, frozenset[str]] = {
    "attackVector": frozenset(
        {"NETWORK", "ADJACENT_NETWORK", "LOCAL", "PHYSICAL"}
    ),
    "attackComplexity": frozenset({"LOW", "HIGH"}),
    "privilegesRequired": frozenset({"NONE", "LOW", "HIGH"}),
    "userInteraction": frozenset({"NONE", "REQUIRED"}),
    "scope": frozenset({"UNCHANGED", "CHANGED"}),
    "confidentialityImpact": frozenset({"NONE", "LOW", "HIGH"}),
    "integrityImpact": frozenset({"NONE", "LOW", "HIGH"}),
    "availabilityImpact": frozenset({"NONE", "LOW", "HIGH"}),
}

# Варіант -> (поріг T, поле field, значення expected), розділ 4.
VARIANT_RULES: dict[int, tuple[float, str, str]] = {
    1: (7.0, "attackVector", "NETWORK"),
    2: (8.0, "attackComplexity", "LOW"),
    3: (7.0, "privilegesRequired", "NONE"),
    4: (8.0, "userInteraction", "NONE"),
    5: (7.0, "confidentialityImpact", "HIGH"),
    6: (7.0, "integrityImpact", "HIGH"),
    7: (7.0, "availabilityImpact", "HIGH"),
    8: (9.0, "scope", "CHANGED"),
    9: (5.0, "attackVector", "LOCAL"),
    10: (6.0, "privilegesRequired", "LOW"),
    11: (6.0, "userInteraction", "REQUIRED"),
    12: (6.0, "confidentialityImpact", "LOW"),
    13: (6.0, "integrityImpact", "LOW"),
    14: (6.0, "availabilityImpact", "LOW"),
    15: (8.0, "attackComplexity", "HIGH"),
}

REJECTED_STATUS = "Rejected"


def _optional_text(container: dict[str, Any], key: str, where: str) -> Any:
    """Повернути None для відсутнього ключа або непорожній рядок."""
    if key not in container:
        return None
    value = container[key]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{where}.{key} має бути непорожнім рядком")
    return value


def _english_description(cve: dict[str, Any]) -> str | None:
    """Перший непорожній англійський опис або None."""
    if "descriptions" not in cve:
        return None
    descriptions = cve["descriptions"]
    if not isinstance(descriptions, list):
        raise ValueError("cve.descriptions має бути списком")
    for item in descriptions:
        if not isinstance(item, dict):
            raise ValueError("елемент cve.descriptions має бути об'єктом")
        lang = item.get("lang")
        value = item.get("value")
        if not isinstance(lang, str) or not isinstance(value, str):
            raise ValueError("lang і value в описі мають бути рядками")
    for item in descriptions:
        if item["lang"] == "en" and item["value"].strip():
            return item["value"]
    return None


def _select_metric(cve: dict[str, Any]) -> dict[str, Any] | None:
    """Вибрати оцінку CVSS v3.1: перша Primary, інакше перша в списку."""
    if "metrics" not in cve:
        return None
    metrics = cve["metrics"]
    if not isinstance(metrics, dict):
        raise ValueError("cve.metrics має бути об'єктом")
    if "cvssMetricV31" not in metrics:
        return None
    items = metrics["cvssMetricV31"]
    if not isinstance(items, list):
        raise ValueError("metrics.cvssMetricV31 має бути списком")
    if not items:
        return None
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("елемент cvssMetricV31 має бути об'єктом")
    for item in items:
        if item.get("type") == "Primary":
            return item
    return items[0]


def _check_score(value: Any) -> float:
    """Перевірити baseScore: скінченне число 0..10, не bool."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("baseScore має бути числом")
    if not math.isfinite(value) or not 0 <= value <= 10:
        raise ValueError("baseScore має бути скінченним числом від 0 до 10")
    return float(value)


def extract_record(payload: Any, cve_id: str) -> dict[str, Any] | None:
    """Перевірити відповідь NVD і повернути внутрішній запис.

    Повертає None, якщо пошук не знайшов запису (порожній
    ``vulnerabilities``). Інакше повертає новий словник::

        {
            "cve_id": str,               # cve.id із відповіді
            "vuln_status": str | None,   # vulnStatus або None
            "description": str | None,   # перший англійський опис
            "score": float | None,       # baseScore вибраної оцінки
            "score_source": str | None,  # source вибраної оцінки
            "cvss_version": str | None,  # cvssData.version ("3.1")
            "vector": str | None,        # cvssData.vectorString
            "cvss_data": dict | None,    # копія cvssData вибраної оцінки
        }

    Для статусу Rejected або відсутнього статусу поля оцінки
    дорівнюють None — оцінки не аналізуються. ``payload`` не змінюється.

    Raises:
        ValueError: структура, типи чи значення порушують контракт.

    """
    if not isinstance(payload, dict):
        raise ValueError("відповідь має бути JSON-об'єктом")
    if "vulnerabilities" not in payload:
        raise ValueError("у відповіді немає поля vulnerabilities")
    vulnerabilities = payload["vulnerabilities"]
    if not isinstance(vulnerabilities, list):
        raise ValueError("vulnerabilities має бути списком")
    if not vulnerabilities:
        return None
    if len(vulnerabilities) > 1:
        raise ValueError("для одного ідентифікатора очікувався один запис")

    item = vulnerabilities[0]
    if not isinstance(item, dict) or not isinstance(item.get("cve"), dict):
        raise ValueError("елемент vulnerabilities має містити об'єкт cve")
    cve = item["cve"]
    if cve.get("id") != cve_id:
        raise ValueError("cve.id не збігається із запитаним ідентифікатором")

    record: dict[str, Any] = {
        "cve_id": cve_id,
        "vuln_status": _optional_text(cve, "vulnStatus", "cve"),
        "description": _english_description(cve),
        "score": None,
        "score_source": None,
        "cvss_version": None,
        "vector": None,
        "cvss_data": None,
    }
    status = record["vuln_status"]
    if status is None or status == REJECTED_STATUS:
        return record

    metric = _select_metric(cve)
    if metric is None:
        return record
    cvss_data = metric.get("cvssData")
    if not isinstance(cvss_data, dict):
        raise ValueError("cvssData має бути об'єктом")

    version = _optional_text(cvss_data, "version", "cvssData")
    if version is not None and version != "3.1":
        raise ValueError('cvssData.version має дорівнювати "3.1"')
    if "baseScore" not in cvss_data:
        raise ValueError("у вибраній оцінці немає baseScore")

    record["score"] = _check_score(cvss_data["baseScore"])
    record["score_source"] = _optional_text(metric, "source", "metric")
    record["cvss_version"] = version
    record["vector"] = _optional_text(cvss_data, "vectorString", "cvssData")
    record["cvss_data"] = dict(cvss_data)
    return record


def build_report(
    record: dict[str, Any] | None, cve_id: str, variant: int
) -> dict[str, Any]:
    """Застосувати правило варіанта та сформувати словник звіту.

    Правило: ``score >= T`` і ``cvssData[field] == expected`` у тій
    самій вибраній оцінці. Стани перевіряються в порядку: not_found,
    rejected, insufficient_data, review, other.

    Raises:
        ValueError: невідомий варіант або null чи недопустиме значення
            поля варіанта.

    """
    if isinstance(variant, bool) or variant not in VARIANT_RULES:
        raise ValueError("номер варіанта має бути цілим від 1 до 15")
    threshold, field, expected = VARIANT_RULES[variant]
    report: dict[str, Any] = {
        "cve_id": cve_id,
        "variant": variant,
        "description": None,
        "vuln_status": None,
        "cvss_version": None,
        "score": None,
        "score_source": None,
        "vector": None,
        "rule": {"threshold": threshold, "field": field, "expected": expected},
        "observed": None,
        "decision": "not_found",
    }
    if record is None:
        return report

    report["description"] = record["description"]
    report["vuln_status"] = record["vuln_status"]
    if record["vuln_status"] == REJECTED_STATUS:
        report["decision"] = "rejected"
        return report
    if record["vuln_status"] is None or record["cvss_data"] is None:
        report["decision"] = "insufficient_data"
        return report

    report["cvss_version"] = record["cvss_version"]
    report["score"] = record["score"]
    report["score_source"] = record["score_source"]
    report["vector"] = record["vector"]

    cvss_data = record["cvss_data"]
    if field not in cvss_data:
        report["decision"] = "insufficient_data"
        return report
    observed = cvss_data[field]
    if not isinstance(observed, str) or observed not in ALLOWED_VALUES[field]:
        raise ValueError(f"cvssData.{field} має недопустиме значення")
    report["observed"] = observed

    if record["score"] >= threshold and observed == expected:
        report["decision"] = "review"
    else:
        report["decision"] = "other"
    return report
