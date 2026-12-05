"""Модульні тести перевірки даних і правила варіанта 8."""

import copy
import math

import pytest

from labs.lab04.analysis import build_report, extract_record
from labs.lab04.tests.conftest import SAMPLE_CVE, cve_of, cvss_of

VARIANT = 8  # score >= 9.0 і scope == "CHANGED"


def report_for(payload, variant=VARIANT):
    """Перевірити відповідь і сформувати звіт."""
    record = extract_record(payload, SAMPLE_CVE)
    return build_report(record, SAMPLE_CVE, variant)


# --- межа порога та ознака варіанта ---------------------------------------


@pytest.mark.parametrize(
    "score, scope, expected",
    [
        (8.9, "CHANGED", "other"),  # нижче порога
        (9.0, "CHANGED", "review"),  # рівно на порозі
        (9.1, "CHANGED", "review"),  # вище порога
        (10.0, "UNCHANGED", "other"),  # висока оцінка, інша ознака
    ],
)
def test_threshold_and_field(sample, score, scope, expected):
    """Межі порога 9.0 та невідповідність ознаки scope."""
    data = cvss_of(sample)
    data["baseScore"] = score
    data["scope"] = scope
    report = report_for(sample)
    assert report["decision"] == expected
    assert report["observed"] == scope
    assert report["score"] == score


def test_integer_score_on_threshold(sample):
    """Ціле число 9 на порозі теж дає review."""
    cvss_of(sample)["baseScore"] = 9
    cvss_of(sample)["scope"] = "CHANGED"
    assert report_for(sample)["decision"] == "review"


def test_sample_gives_other_for_variant_8(sample):
    """Повний звіт для синтетичного прикладу (варіант 8)."""
    report = report_for(sample)
    assert report == {
        "cve_id": "CVE-2099-10001",
        "variant": 8,
        "description": "Synthetic vulnerability for offline API testing.",
        "vuln_status": "Analyzed",
        "cvss_version": "3.1",
        "score": 9.8,
        "score_source": "nvd@nist.gov",
        "vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
        "rule": {"threshold": 9.0, "field": "scope", "expected": "CHANGED"},
        "observed": "UNCHANGED",
        "decision": "other",
    }


def test_sample_gives_review_for_variant_1(sample):
    """Той самий приклад для варіанта 1 дає review."""
    assert report_for(sample, variant=1)["decision"] == "review"


# --- стани not_found / rejected / insufficient_data ------------------------


def test_not_found(sample):
    """Порожній vulnerabilities — not_found, поля оцінки null."""
    sample["vulnerabilities"] = []
    report = report_for(sample)
    assert report["decision"] == "not_found"
    assert report["rule"] == {
        "threshold": 9.0,
        "field": "scope",
        "expected": "CHANGED",
    }
    for key in (
        "description",
        "vuln_status",
        "cvss_version",
        "score",
        "score_source",
        "vector",
        "observed",
    ):
        assert report[key] is None


def test_rejected_ignores_high_score(sample):
    """Статус Rejected має пріоритет над високою оцінкою."""
    cve_of(sample)["vulnStatus"] = "Rejected"
    cvss_of(sample)["scope"] = "CHANGED"
    report = report_for(sample)
    assert report["decision"] == "rejected"
    assert report["vuln_status"] == "Rejected"
    assert report["description"].startswith("Synthetic")
    assert report["score"] is None
    assert report["observed"] is None


def test_missing_status_is_insufficient(sample):
    """Без vulnStatus — insufficient_data."""
    del cve_of(sample)["vulnStatus"]
    report = report_for(sample)
    assert report["decision"] == "insufficient_data"
    assert report["vuln_status"] is None
    assert report["score"] is None


@pytest.mark.parametrize("where", ["metrics", "cvssMetricV31", "empty"])
def test_missing_score_is_insufficient(sample, where):
    """Немає оцінки CVSS v3.1 — insufficient_data."""
    cve = cve_of(sample)
    if where == "metrics":
        del cve["metrics"]
    elif where == "cvssMetricV31":
        del cve["metrics"]["cvssMetricV31"]
    else:
        cve["metrics"]["cvssMetricV31"] = []
    report = report_for(sample)
    assert report["decision"] == "insufficient_data"
    assert report["score"] is None
    assert report["observed"] is None


def test_missing_variant_field_is_insufficient(sample):
    """Немає поля scope — insufficient_data."""
    del cvss_of(sample)["scope"]
    report = report_for(sample)
    assert report["decision"] == "insufficient_data"
    assert report["observed"] is None
    assert report["score"] == 9.8


# --- вибір оцінки ------------------------------------------------------------


def make_metric(source, mtype, score, scope):
    """Створити оцінку CVSS v3.1 з потрібними полями."""
    return {
        "source": source,
        "type": mtype,
        "cvssData": {"version": "3.1", "baseScore": score, "scope": scope},
    }


def test_primary_has_priority_over_earlier_secondary(sample):
    """Primary вибирається навіть після Secondary."""
    cve_of(sample)["metrics"]["cvssMetricV31"] = [
        make_metric("vendor@example", "Secondary", 9.9, "CHANGED"),
        make_metric("nvd@nist.gov", "Primary", 5.0, "UNCHANGED"),
    ]
    report = report_for(sample)
    assert report["score_source"] == "nvd@nist.gov"
    assert report["score"] == 5.0
    assert report["decision"] == "other"


def test_without_primary_first_metric_is_used(sample):
    """Без Primary береться перша оцінка списку."""
    cve_of(sample)["metrics"]["cvssMetricV31"] = [
        make_metric("first@example", "Secondary", 9.5, "CHANGED"),
        make_metric("second@example", "Secondary", 1.0, "UNCHANGED"),
    ]
    report = report_for(sample)
    assert report["score_source"] == "first@example"
    assert report["decision"] == "review"


def test_optional_fields_absent_become_null(sample):
    """Відсутні необов'язкові поля стають null."""
    data = cvss_of(sample)
    del data["version"]
    del data["vectorString"]
    del cve_of(sample)["metrics"]["cvssMetricV31"][0]["source"]
    del cve_of(sample)["descriptions"]
    report = report_for(sample)
    assert report["cvss_version"] is None
    assert report["vector"] is None
    assert report["score_source"] is None
    assert report["description"] is None
    assert report["decision"] == "other"


def test_first_non_empty_english_description(sample):
    """Береться перший непорожній англійський опис."""
    cve_of(sample)["descriptions"] = [
        {"lang": "es", "value": "Descripción"},
        {"lang": "en", "value": "   "},
        {"lang": "en", "value": "Second English text"},
    ]
    assert report_for(sample)["description"] == "Second English text"


# --- помилки даних ---------------------------------------------------------


@pytest.mark.parametrize("bad", [None, "", "changed", 1, ["CHANGED"]])
def test_bad_variant_field_raises(sample, bad):
    """Значення null або недопустиме значення scope — ValueError."""
    cvss_of(sample)["scope"] = bad
    with pytest.raises(ValueError):
        report_for(sample)


@pytest.mark.parametrize(
    "bad_score", ["9.8", True, None, -0.1, 10.1, math.inf, math.nan]
)
def test_bad_score_raises(sample, bad_score):
    """Некоректний baseScore — ValueError."""
    cvss_of(sample)["baseScore"] = bad_score
    with pytest.raises(ValueError):
        extract_record(sample, SAMPLE_CVE)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda p: p.update(vulnerabilities=None),
        lambda p: p.pop("vulnerabilities"),
        lambda p: p["vulnerabilities"].append({"cve": {}}),
        lambda p: p["vulnerabilities"][0].update(cve="text"),
        lambda p: cve_of(p).update(id="CVE-2099-99999"),
        lambda p: cve_of(p).update(vulnStatus=""),
        lambda p: cve_of(p).update(metrics=None),
        lambda p: cve_of(p)["metrics"].update(cvssMetricV31=None),
        lambda p: cve_of(p)["metrics"].update(cvssMetricV31=["x"]),
        lambda p: cve_of(p)["metrics"]["cvssMetricV31"][0].update(
            cvssData=None
        ),
        lambda p: cvss_of(p).update(version="3.0"),
        lambda p: cvss_of(p).update(vectorString=""),
        lambda p: cve_of(p).update(descriptions="text"),
    ],
    ids=[
        "vulns-null",
        "vulns-missing",
        "two-records",
        "cve-not-object",
        "other-id",
        "empty-status",
        "metrics-null",
        "v31-null",
        "metric-not-object",
        "cvssdata-null",
        "wrong-version",
        "empty-vector",
        "descriptions-not-list",
    ],
)
def test_structure_errors_raise(sample, mutate):
    """Порушення структури відповіді — ValueError."""
    mutate(sample)
    with pytest.raises(ValueError):
        extract_record(sample, SAMPLE_CVE)


def test_payload_not_object_raises():
    """Відповідь-не-об'єкт — ValueError."""
    with pytest.raises(ValueError):
        extract_record([], SAMPLE_CVE)


@pytest.mark.parametrize("variant", [0, 16, True])
def test_bad_variant_number_raises(sample, variant):
    """Невідомий номер варіанта — ValueError."""
    record = extract_record(sample, SAMPLE_CVE)
    with pytest.raises(ValueError):
        build_report(record, SAMPLE_CVE, variant)


def test_payload_is_not_modified(sample):
    """Аналіз не змінює вхідний словник."""
    before = copy.deepcopy(sample)
    report_for(sample)
    assert sample == before
