"""Тести командного інтерфейсу та інтеграційний локальний запуск."""

import json
from unittest.mock import Mock

import pytest

from labs.lab04 import api_client, main
from labs.lab04.tests.conftest import SAMPLE_CVE, SAMPLE_PATH


def test_local_run_prints_report(capsys, monkeypatch):
    """Локальний запуск друкує звіт без мережі."""
    network = Mock(side_effect=AssertionError("мережа не потрібна"))
    monkeypatch.setattr(main.api_client, "fetch_response", network)

    code = main.main(["--cve", SAMPLE_CVE, "--input", str(SAMPLE_PATH)])

    out, err = capsys.readouterr()
    assert code == 0
    assert err == ""
    report = json.loads(out)
    assert report["decision"] == "other"
    assert report["variant"] == 8
    assert report["observed"] == "UNCHANGED"
    network.assert_not_called()


def test_network_mode_uses_client(capsys, monkeypatch, sample):
    """Без --input викликається API-клієнт."""
    fake_fetch = Mock(return_value=sample)
    monkeypatch.setattr(main.api_client, "fetch_response", fake_fetch)

    code = main.main(["--cve", SAMPLE_CVE])

    assert code == 0
    fake_fetch.assert_called_once_with(SAMPLE_CVE)
    assert json.loads(capsys.readouterr().out)["score"] == 9.8


def test_not_found_is_success(capsys, monkeypatch):
    """not_found — це успішний звіт, код 0."""
    monkeypatch.setattr(
        main.api_client,
        "fetch_response",
        Mock(return_value={"vulnerabilities": []}),
    )
    assert main.main(["--cve", SAMPLE_CVE]) == 0
    assert json.loads(capsys.readouterr().out)["decision"] == "not_found"


def test_api_error_exit_code_1(capsys, monkeypatch):
    """Помилка API — код 1, повідомлення у stderr."""
    monkeypatch.setattr(
        main.api_client,
        "fetch_response",
        Mock(side_effect=api_client.ApiError("NVD повернув HTTP-помилку")),
    )
    assert main.main(["--cve", SAMPLE_CVE]) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert "HTTP" in err
    assert "Traceback" not in err


def test_missing_file(capsys, tmp_path):
    """Відсутній файл — код 1."""
    missing = tmp_path / "absent.json"
    assert main.main(["--cve", SAMPLE_CVE, "--input", str(missing)]) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert "не знайдено" in err


def test_invalid_json_file(capsys, tmp_path):
    """Некоректний JSON у файлі — код 1."""
    broken = tmp_path / "broken.json"
    broken.write_text("{ not json", encoding="utf-8")
    assert main.main(["--cve", SAMPLE_CVE, "--input", str(broken)]) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert "некоректний JSON" in err


def test_invalid_structure_file(capsys, tmp_path):
    """Некоректна структура у файлі — код 1."""
    bad = tmp_path / "bad.json"
    bad.write_text('{"vulnerabilities": "oops"}', encoding="utf-8")
    assert main.main(["--cve", SAMPLE_CVE, "--input", str(bad)]) == 1
    assert "некоректні дані" in capsys.readouterr().err


def test_other_cve_in_file_is_error(capsys):
    """Файл з іншим CVE — помилка даних, код 1."""
    code = main.main(["--cve", "CVE-2021-44228", "--input", str(SAMPLE_PATH)])
    assert code == 1
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize(
    "cve",
    ["cve-2099-10001", "CVE-99-1234", "CVE-2099-123", "CVE-2099-10001x"],
)
def test_bad_cve_argument_exit_2(capsys, cve):
    """Некоректний --cve — код 2."""
    with pytest.raises(SystemExit) as exc:
        main.main(["--cve", cve])
    assert exc.value.code == 2
    assert "CVE" in capsys.readouterr().err


def test_missing_cve_argument_exit_2():
    """Без --cve — код 2."""
    with pytest.raises(SystemExit) as exc:
        main.main([])
    assert exc.value.code == 2


@pytest.mark.parametrize("variant", [0, 16, 23, True, "8"])
def test_bad_variant_number_exit_2(capsys, monkeypatch, variant):
    """Некоректний номер варіанта — код 2."""
    monkeypatch.setattr(main, "VARIANT_NUMBER", variant)
    assert main.main(["--cve", SAMPLE_CVE, "--input", str(SAMPLE_PATH)]) == 2
    assert "варіант" in capsys.readouterr().err
