"""CLI ЛР №5: дві HTML-сторінки → чотири файли аналітичного звіту.

Приклад::

    python -m labs.lab05.main --input-dir labs/lab05/data/variant_08 \
        --output-dir labs/lab05/results/run_01
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from labs.lab05.analysis import ComputationError, analyze
from labs.lab05.parsing import PageStructureError, load_raw_table

# Персональний номер студента — 23, а наборів даних 15. Як і в ЛР №1–4,
# номер даних обчислено циклічно в shared/student.py: (23 - 1) % 15 + 1 = 8.
from shared.student import DATA_VARIANT as VARIANT_NUMBER

# Налаштування лише свого варіанта (розділ 5 методички).
VARIANT_SETTINGS: dict[int, dict[str, Any]] = {
    8: {
        "domain": "Спортивні тренування: тренування",
        "x": "Тривалість, хв",
        "y": "Витрати енергії, ккал",
        "threshold": 500,
    },
}

OUTPUT_FILES = (
    "clean.csv",
    "rejected.csv",
    "group_summary.csv",
    "summary.json",
)

EXIT_OK = 0
EXIT_ERROR = 1


def build_parser() -> argparse.ArgumentParser:
    """Створити парсер аргументів командного рядка."""
    parser = argparse.ArgumentParser(
        prog="python -m labs.lab05.main",
        description="Аналіз двох HTML-сторінок свого варіанта.",
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        required=True,
        help="каталог з page_1.html і page_2.html",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="новий або порожній каталог для результатів",
    )
    return parser


def _error(message: str) -> None:
    """Вивести повідомлення про помилку у stderr."""
    print(f"Помилка: {message}", file=sys.stderr)


def _output_dir_is_busy(path: Path) -> bool:
    """Чи існує каталог результатів і чи є в ньому щось."""
    return path.is_dir() and any(path.iterdir())


def write_results(result: dict[str, Any], output_dir: Path) -> None:
    """Записати чотири вихідні файли (UTF-8, CSV без індексу).

    Raises:
        OSError: каталог чи файл не вдалося створити або записати.

    """
    output_dir.mkdir(parents=True, exist_ok=True)
    result["clean"].to_csv(
        output_dir / "clean.csv",
        index=False,
        encoding="utf-8",
        date_format="%Y-%m-%d",
    )
    result["rejected"].to_csv(
        output_dir / "rejected.csv", index=False, encoding="utf-8"
    )
    result["group_summary"].to_csv(
        output_dir / "group_summary.csv", index=False, encoding="utf-8"
    )
    text = json.dumps(
        result["summary"], ensure_ascii=False, indent=2, allow_nan=False
    )
    (output_dir / "summary.json").write_text(text + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    """Запустити обробку та повернути код завершення."""
    args = build_parser().parse_args(argv)
    settings = VARIANT_SETTINGS.get(VARIANT_NUMBER)
    if settings is None:
        _error(f"немає налаштувань для варіанта {VARIANT_NUMBER}")
        return EXIT_ERROR

    output_dir: Path = args.output_dir
    if output_dir.exists() and not output_dir.is_dir():
        _error(f"{output_dir} існує і не є каталогом")
        return EXIT_ERROR
    if _output_dir_is_busy(output_dir):
        _error(
            f"каталог {output_dir} не порожній; щоб не перезаписати "
            "попередні результати, вкажіть новий або порожній каталог"
        )
        return EXIT_ERROR

    # 1. Читання, перевірка та аналіз — без запису на диск.
    try:
        raw = load_raw_table(args.input_dir)
        result = analyze(raw, VARIANT_NUMBER, settings["threshold"])
    except FileNotFoundError as exc:
        _error(f"не знайдено вхідний файл {exc.filename}")
        return EXIT_ERROR
    except UnicodeDecodeError:
        _error(f"файл у {args.input_dir} не в кодуванні UTF-8")
        return EXIT_ERROR
    except PageStructureError as exc:
        _error(f"неправильна структура сторінки: {exc}")
        return EXIT_ERROR
    except ComputationError as exc:
        _error(f"помилка обчислення: {exc}")
        return EXIT_ERROR
    except ValueError as exc:
        _error(str(exc))
        return EXIT_ERROR
    except OSError as exc:
        _error(f"не вдалося прочитати {exc.filename or args.input_dir}")
        return EXIT_ERROR

    # 2. Запис результатів.
    try:
        write_results(result, output_dir)
    except (OSError, ValueError):
        _error(
            f"не вдалося записати результати в {output_dir}; "
            "результат неповний"
        )
        return EXIT_ERROR

    quality = result["summary"]["quality"]
    print(
        f"Готово: варіант {VARIANT_NUMBER}, поріг y >= "
        f"{settings['threshold']}; карток {quality['raw_count']}, "
        f"чистих рядків {quality['clean_count']}."
    )
    for name in OUTPUT_FILES:
        print(f"  {output_dir / name}")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
