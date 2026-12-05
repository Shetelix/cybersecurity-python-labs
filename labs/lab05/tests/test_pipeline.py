"""Тести парсингу, очищення, зведень, кореляції та запуску ЛР №5."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from labs.lab05 import main
from labs.lab05.analysis import (
    analyze,
    clean_table,
    group_summary,
    numpy_summary,
    pearson,
)
from labs.lab05.parsing import PageStructureError, parse_page

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "variant_08"


def card(record_id="A-1", day="2026-10-19", group="group-1", x="1", y="10"):
    """HTML однієї картки з указаними полями."""
    return (
        f'<article class="measurement" data-id="{record_id}">'
        f'<h2>Obs <span>1</span></h2><time datetime="{day}">Date</time>'
        f'<span class="group"> {group} </span><span class="x"> {x} </span>'
        f'<span class="y"> {y} </span></article>'
    )


def page(*cards: str) -> str:
    """Сторінка зі службовим числом поза контейнером і картками в ньому."""
    return (
        '<html><body><aside><span class="y">999999</span></aside>'
        f'<main id="measurements">{"".join(cards)}</main></body></html>'
    )


def raw_from(*cards: str) -> pd.DataFrame:
    """Первинна таблиця з карток однієї сторінки."""
    return pd.DataFrame(parse_page(page(*cards), "page_1.html"))


@pytest.fixture
def control_raw() -> pd.DataFrame:
    """Контрольний приклад 6.2: x=[1,2,3], y=[10, пропуск, 30]."""
    return raw_from(
        card("C-1", x="1", y="10"),
        card("C-2", x="2", y=""),
        card("C-3", x="3", y="30"),
    )


# --- розбір HTML ---------------------------------------------------------


def test_card_inside_container_is_parsed_outside_is_skipped():
    """Картка з контейнера потрапляє до таблиці, елемент поза ним — ні."""
    records = parse_page(page(card(x=" 12,5 ")), "page_1.html")
    assert records == [
        {
            "source_file": "page_1.html",
            "card_index": 1,
            "record_id": "A-1",
            "observed_at": "2026-10-19",
            "group": "group-1",
            "x": "12,5",
            "y": "10",
        }
    ]


def test_card_outside_container_is_ignored():
    """Картка article.measurement поза main#measurements не є записом."""
    html = page(card("IN")).replace("<aside>", "<aside>" + card("OUT"))
    ids = [r["record_id"] for r in parse_page(html, "page_1.html")]
    assert ids == ["IN"]


def test_missing_field_becomes_empty_string():
    """Відсутній елемент .y зберігається як порожній рядок."""
    html = page(card().replace('<span class="y"> 10 </span>', ""))
    assert parse_page(html, "page_2.html")[0]["y"] == ""


@pytest.mark.parametrize(
    "html",
    [
        "<html><body><p>немає контейнера</p></body></html>",
        '<html><body><main id="measurements"></main></body></html>',
    ],
)
def test_bad_structure_raises(html):
    """Без контейнера або карток — помилка структури сторінки."""
    with pytest.raises(PageStructureError):
        parse_page(html, "page_1.html")


# --- очищення ------------------------------------------------------------


def test_decimal_comma_is_converted():
    """Десяткова кома перетворюється на число."""
    clean, _, _ = clean_table(raw_from(card(x="2,5", y="12,75")))
    assert clean.loc[0, "x"] == pytest.approx(2.5)
    assert clean.loc[0, "y"] == pytest.approx(12.75)


@pytest.mark.parametrize("missing", ["", "—"])
def test_missing_y_is_kept(missing):
    """Запис із дозволеним пропуском y зберігається, y — NaN, не 0."""
    clean, rejected, quality = clean_table(raw_from(card(y=missing)))
    assert len(clean) == 1
    assert pd.isna(clean.loc[0, "y"])
    assert rejected.empty
    assert quality["missing_y_count"] == 1


@pytest.mark.parametrize(
    "fields, reason",
    [
        ({"y": "abc"}, "y містить неправильний числовий текст"),
        ({"y": "-5"}, "y від'ємне"),
        ({"x": ""}, "відсутнє обов'язкове значення x"),
        ({"x": "inf"}, "x не є скінченним числом"),
        ({"x": "nan"}, "x не є скінченним числом"),
        ({"record_id": " "}, "порожній record_id"),
        ({"day": "2026-02-30"}, "observed_at не є реальною датою"),
        ({"day": "2026-2-3"}, "observed_at не є реальною датою"),
        ({"group": "group-5"}, "недопустима група"),
    ],
)
def test_bad_rows_are_rejected_with_reason(fields, reason):
    """Помилковий рядок відхиляється з конкретною причиною."""
    clean, rejected, quality = clean_table(
        raw_from(card("OK"), card(**{"record_id": "BAD", **fields}))
    )
    assert list(clean["record_id"]) == ["OK"]
    assert len(rejected) == 1
    assert rejected.loc[0, "reason"].startswith(reason)
    assert quality["rejected_count"] == 1


def test_rejected_keeps_raw_fields_and_headers():
    """Таблиця rejected зберігає первинний текст; порожній має заголовки."""
    _, rejected, _ = clean_table(raw_from(card(y="7,5"), card("B", y="xx")))
    assert rejected.loc[0, "y"] == "xx"
    assert "reason" in rejected.columns
    _, empty, _ = clean_table(raw_from(card()))
    assert empty.empty
    assert "reason" in empty.columns


def test_duplicate_keeps_first_valid_record():
    """Залишається перша придатна поява; повторення рахується окремо."""
    first = pd.DataFrame(parse_page(page(card("D", y="1")), "page_1.html"))
    second = pd.DataFrame(
        parse_page(page(card("BAD", y="?"), card("D", y="2")), "page_2.html")
    )
    clean, _, quality = clean_table(pd.concat([first, second]))
    assert list(clean["record_id"]) == ["D"]
    assert clean.loc[0, "y"] == 1.0
    assert clean.loc[0, "source_file"] == "page_1.html"
    assert quality == {
        "raw_count": 3,
        "rejected_count": 1,
        "duplicate_count": 1,
        "clean_count": 1,
        "missing_y_count": 0,
    }


def test_invalid_first_occurrence_does_not_hide_valid_duplicate():
    """Непридатна перша поява не є дублікатом: зберігається друга."""
    clean, _, quality = clean_table(
        raw_from(card("D", x="-1"), card("D", x="4"))
    )
    assert clean.loc[0, "x"] == 4.0
    assert quality["duplicate_count"] == 0


# --- контрольний приклад 6.2 ---------------------------------------------


def test_control_group_summary(control_raw):
    """Групове зведення для x=[1,2,3], y=[10, None, 30], T=30."""
    clean, _, _ = clean_table(control_raw)
    summary = group_summary(clean, threshold=30)
    assert summary.to_dict("records") == [
        {
            "group": "group-1",
            "rows": 3,
            "known_y": 2,
            "missing_y": 1,
            "mean_y": pytest.approx(20.0),
            "median_y": pytest.approx(20.0),
            "above_count": 1,
        }
    ]


def test_control_summary_json(control_raw):
    """Словник summary для контрольного прикладу збігається зі зразком 6.2."""
    result = analyze(control_raw, variant=1, threshold=30)
    assert result["summary"] == {
        "variant": 1,
        "threshold": 30,
        "quality": {
            "raw_count": 3,
            "rejected_count": 0,
            "duplicate_count": 0,
            "clean_count": 3,
            "missing_y_count": 1,
        },
        "numpy_summary": {"mean_y": 20.0, "std_y": 10.0},
        "correlation": {
            "overall": {"pairs": 2, "r": None, "status": "insufficient_data"},
            "by_group": {
                "group-1": {
                    "pairs": 2,
                    "r": None,
                    "status": "insufficient_data",
                }
            },
        },
    }


def test_threshold_boundary_is_inclusive():
    """Значення y == T потрапляє до відбору, трохи менше — ні."""
    clean, _, _ = clean_table(
        raw_from(card("A", y="499,99"), card("B", y="500"))
    )
    assert group_summary(clean, 500).loc[0, "above_count"] == 1


def test_group_without_known_y():
    """Немає відомих y: mean/median порожні, above_count = 0."""
    clean, _, _ = clean_table(raw_from(card(y=""), card("B", y="—")))
    row = group_summary(clean, 1).iloc[0]
    assert pd.isna(row["mean_y"])
    assert pd.isna(row["median_y"])
    assert row["above_count"] == 0
    assert numpy_summary(clean) == {"mean_y": None, "std_y": None}


# --- кореляція -----------------------------------------------------------


def test_negative_correlation():
    """Пари x=[1,2,3], y=[3,2,1] дають r ≈ -1."""
    result = pearson(np.array([1.0, 2.0, 3.0]), np.array([3.0, 2.0, 1.0]))
    assert result["status"] == "ok"
    assert result["pairs"] == 3
    assert result["r"] == pytest.approx(-1.0)


def test_constant_input_status():
    """Сталий x при достатній кількості пар — constant_input, r = None."""
    result = pearson(np.array([5.0, 5.0, 5.0]), np.array([1.0, 2.0, 3.0]))
    assert result == {"pairs": 3, "r": None, "status": "constant_input"}


def test_pairs_checked_before_constant():
    """Дві пари — insufficient_data, навіть якщо стовпець сталий."""
    result = pearson(np.array([5.0, 5.0]), np.array([1.0, 2.0]))
    assert result["status"] == "insufficient_data"


# --- повний запуск -------------------------------------------------------


def test_full_run_on_variant_data(tmp_path, capsys):
    """Запуск на даних варіанта 8 дає контрольні кількості з розділу 6.1."""
    out = tmp_path / "run"
    code = main.main(["--input-dir", str(DATA_DIR), "--output-dir", str(out)])
    assert code == 0
    assert sorted(p.name for p in out.iterdir()) == sorted(main.OUTPUT_FILES)
    assert "Готово" in capsys.readouterr().out

    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["variant"] == 8
    assert summary["threshold"] == 500
    assert summary["quality"] == {
        "raw_count": 40,
        "rejected_count": 4,
        "duplicate_count": 2,
        "clean_count": 34,
        "missing_y_count": 2,
    }
    assert summary["correlation"]["overall"]["pairs"] == 32
    assert summary["correlation"]["by_group"]["group-4"] == {
        "pairs": 8,
        "r": None,
        "status": "constant_input",
    }
    groups = pd.read_csv(out / "group_summary.csv")
    assert list(groups["rows"]) == [9, 9, 8, 8]
    assert list(groups["known_y"]) == [8, 8, 8, 8]
    clean = pd.read_csv(out / "clean.csv", keep_default_na=False)
    assert (clean["y"] == "").sum() == 2


def test_non_empty_output_dir_is_not_overwritten(tmp_path, capsys):
    """Непорожній каталог результатів не перезаписується."""
    old = tmp_path / "summary.json"
    old.write_text("old", encoding="utf-8")
    code = main.main(
        ["--input-dir", str(DATA_DIR), "--output-dir", str(tmp_path)]
    )
    assert code == 1
    assert old.read_text(encoding="utf-8") == "old"
    assert "не порожній" in capsys.readouterr().err


def test_missing_input_file(tmp_path, capsys):
    """Відсутній page_1.html — ненульовий код і жодного вихідного файла."""
    out = tmp_path / "out"
    code = main.main(["--input-dir", str(tmp_path), "--output-dir", str(out)])
    assert code == 1
    assert not out.exists()
    err = capsys.readouterr().err
    assert "page_1.html" in err
    assert "Traceback" not in err


def test_bad_utf8_and_bad_structure(tmp_path, capsys):
    """Неправильний UTF-8 і неправильна структура дають код 1."""
    src = tmp_path / "src"
    src.mkdir()
    (src / "page_1.html").write_bytes(b"\xff\xfe\x00bad")
    (src / "page_2.html").write_text(page(card()), encoding="utf-8")
    out = tmp_path / "out"
    assert main.main(["--input-dir", str(src), "--output-dir", str(out)]) == 1
    assert "UTF-8" in capsys.readouterr().err

    (src / "page_1.html").write_text("<p>без карток</p>", encoding="utf-8")
    assert main.main(["--input-dir", str(src), "--output-dir", str(out)]) == 1
    assert "структура" in capsys.readouterr().err
    assert not out.exists()


def test_no_valid_rows_is_error(tmp_path, capsys):
    """Немає придатних рядків після очищення — код 1."""
    src = tmp_path / "src"
    src.mkdir()
    for name in ("page_1.html", "page_2.html"):
        (src / name).write_text(page(card(x="-1")), encoding="utf-8")
    out = tmp_path / "out"
    assert main.main(["--input-dir", str(src), "--output-dir", str(out)]) == 1
    assert "придатних" in capsys.readouterr().err
