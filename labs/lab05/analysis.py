"""Очищення первинної таблиці, групові зведення, NumPy та кореляція."""

import math
import re
from datetime import date
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

ALLOWED_GROUPS = ("group-1", "group-2", "group-3", "group-4")
MISSING_Y_MARKS = frozenset({"", "—"})
DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
MIN_PAIRS = 3

CLEAN_COLUMNS = [
    "record_id",
    "observed_at",
    "group",
    "x",
    "y",
    "source_file",
    "card_index",
]
SUMMARY_COLUMNS = [
    "group",
    "rows",
    "known_y",
    "missing_y",
    "mean_y",
    "median_y",
    "above_count",
]


class ComputationError(Exception):
    """Обчислення дало NaN або нескінченність."""


def _is_valid_date(text: str) -> bool:
    """Чи є рядок реальною календарною датою точно у форматі YYYY-MM-DD."""
    if DATE_PATTERN.fullmatch(text) is None:
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def _to_number(text: pd.Series) -> pd.Series:
    """Прибрати крайні пробіли, замінити кому крапкою, перетворити на число.

    Текст, який не є числом, стає NaN (``errors="coerce"``); тому
    дозволені пропуски потрібно визначати за первинним текстом.
    """
    normalized = text.astype(str).str.strip().str.replace(",", ".")
    return pd.to_numeric(normalized, errors="coerce")


def clean_table(
    raw: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, int]]:
    """Застосувати правила очищення розділу 3.3.

    Повертає ``(clean, rejected, quality)``:

    - ``clean`` — придатні рядки без повторних ``record_id``; ``x``, ``y``
      числові (пропущений ``y`` — NaN), ``observed_at`` — дата;
    - ``rejected`` — первинні поля непридатних рядків і колонка ``reason``;
    - ``quality`` — raw_count, rejected_count, duplicate_count,
      clean_count, missing_y_count.

    Вхідна таблиця не змінюється.
    """
    data = raw.copy()
    for column in ("record_id", "observed_at", "group", "x", "y"):
        data[column] = data[column].fillna("").astype(str).str.strip()

    x_num = _to_number(data["x"])
    y_missing = data["y"].isin(MISSING_Y_MARKS)
    y_num = _to_number(data["y"]).where(~y_missing)

    bad_x = x_num.isna() | ~np.isfinite(x_num)
    bad_y = ~y_missing & (y_num.isna() | ~np.isfinite(y_num))

    # Причини перевіряються в порядку правил; береться перша, що спрацювала.
    reasons = [
        (data["record_id"] == "", "порожній record_id"),
        (
            ~data["observed_at"].map(_is_valid_date),
            "observed_at не є реальною датою у форматі YYYY-MM-DD",
        ),
        (~data["group"].isin(ALLOWED_GROUPS), "недопустима група"),
        (data["x"] == "", "відсутнє обов'язкове значення x"),
        (bad_x, "x не є скінченним числом"),
        (x_num < 0, "x від'ємне"),
        (bad_y, "y містить неправильний числовий текст"),
        (y_num < 0, "y від'ємне"),
    ]
    reason = pd.Series("", index=data.index, dtype=object)
    for mask, text in reversed(reasons):
        reason = reason.mask(mask.fillna(False).astype(bool), text)

    rejected_mask = reason != ""
    rejected = raw.loc[rejected_mask].copy()
    rejected["reason"] = reason[rejected_mask]
    rejected = rejected.reset_index(drop=True)

    valid = data.loc[~rejected_mask].copy()
    valid["x"] = x_num[~rejected_mask].astype(float)
    valid["y"] = y_num[~rejected_mask].astype(float)
    valid["observed_at"] = pd.to_datetime(
        valid["observed_at"], format="%Y-%m-%d"
    )
    # Рядки вже впорядковані: page_1 (картки 1..), потім page_2.
    clean = valid.drop_duplicates(subset="record_id", keep="first")
    clean = clean[CLEAN_COLUMNS].reset_index(drop=True)

    quality = {
        "raw_count": len(raw),
        "rejected_count": int(rejected_mask.sum()),
        "duplicate_count": len(valid) - len(clean),
        "clean_count": len(clean),
        "missing_y_count": int(clean["y"].isna().sum()),
    }
    total = (
        quality["rejected_count"]
        + quality["duplicate_count"]
        + quality["clean_count"]
    )
    if total != quality["raw_count"]:
        raise ComputationError("порушено баланс кількостей рядків")
    return clean, rejected, quality


def group_summary(clean: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """Зведення по групах: кількості, середнє, медіана, кількість y >= T."""
    grouped = clean.groupby("group", sort=True)
    summary = grouped.agg(
        rows=("y", "size"),
        known_y=("y", "count"),
        mean_y=("y", "mean"),
        median_y=("y", "median"),
    )
    summary["missing_y"] = summary["rows"] - summary["known_y"]
    # NaN >= T дає False, тому невідомі y не потрапляють до відбору.
    summary["above_count"] = (
        (clean["y"] >= threshold).groupby(clean["group"]).sum().astype(int)
    )
    return summary.reset_index()[SUMMARY_COLUMNS]


def numpy_summary(clean: pd.DataFrame) -> dict[str, float | None]:
    """Середнє та стандартне відхилення (ddof=0) усіх відомих y.

    Raises:
        ComputationError: результат NaN або нескінченність.

    """
    values = clean["y"].dropna().to_numpy(dtype=float)
    if values.size == 0:
        return {"mean_y": None, "std_y": None}
    if not np.all(np.isfinite(values)):
        raise ComputationError("масив y містить нескінченні значення")
    mean = float(np.mean(values))
    std = float(np.std(values, ddof=0))
    if not (math.isfinite(mean) and math.isfinite(std)):
        raise ComputationError(
            "середнє або стандартне відхилення не скінченні"
        )
    return {"mean_y": mean, "std_y": std}


def pearson(x: np.ndarray, y: np.ndarray) -> dict[str, Any]:
    """Коефіцієнт Пірсона для повних пар з навчальними статусами.

    Спочатку перевіряється кількість пар (менше 3 → insufficient_data),
    потім сталість стовпців (constant_input), лише потім обчислення.

    Raises:
        ComputationError: бібліотека повернула NaN або нескінченність.

    """
    pairs = int(len(x))
    if pairs < MIN_PAIRS:
        return {"pairs": pairs, "r": None, "status": "insufficient_data"}
    if np.ptp(x) == 0 or np.ptp(y) == 0:
        return {"pairs": pairs, "r": None, "status": "constant_input"}
    r = float(stats.pearsonr(x, y).statistic)
    if not math.isfinite(r):
        raise ComputationError("коефіцієнт кореляції не скінченний")
    return {"pairs": pairs, "r": r, "status": "ok"}


def correlations(clean: pd.DataFrame) -> dict[str, Any]:
    """Кореляція x і y для всього набору та для кожної групи."""
    # Одна маска для обох стовпців зберігає відповідність пар.
    complete = clean.loc[clean["x"].notna() & clean["y"].notna()]

    def for_rows(rows: pd.DataFrame) -> dict[str, Any]:
        return pearson(
            rows["x"].to_numpy(dtype=float), rows["y"].to_numpy(dtype=float)
        )

    by_group = {
        group: for_rows(complete[complete["group"] == group])
        for group in sorted(clean["group"].unique())
    }
    return {"overall": for_rows(complete), "by_group": by_group}


def build_summary(
    variant: int,
    threshold: float,
    quality: dict[str, int],
    numpy_result: dict[str, float | None],
    correlation: dict[str, Any],
) -> dict[str, Any]:
    """Скласти словник summary.json із числами Python."""
    return {
        "variant": int(variant),
        "threshold": threshold,
        "quality": {key: int(value) for key, value in quality.items()},
        "numpy_summary": numpy_result,
        "correlation": correlation,
    }


def analyze(
    raw: pd.DataFrame, variant: int, threshold: float
) -> dict[str, Any]:
    """Виконати весь аналіз у пам'яті, нічого не записуючи на диск.

    Повертає словник з ключами clean, rejected, group_summary, summary.

    Raises:
        ValueError: після очищення не лишилося придатних рядків.
        ComputationError: невизначений результат обчислень.

    """
    clean, rejected, quality = clean_table(raw)
    if clean.empty:
        raise ValueError("після очищення не залишилося придатних рядків")
    return {
        "clean": clean,
        "rejected": rejected,
        "group_summary": group_summary(clean, threshold),
        "summary": build_summary(
            variant,
            threshold,
            quality,
            numpy_summary(clean),
            correlations(clean),
        ),
    }
