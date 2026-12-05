"""CLI ЛР №4: звіт про CVE з NVD API або з локального JSON-файла.

Приклади::

    python -m labs.lab04.main --cve CVE-2099-10001 \
        --input labs/lab04/data/nvd_sample.json
    python -m labs.lab04.main --cve CVE-2021-44228
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from labs.lab04 import analysis, api_client

# Персональний номер студента — 23, а в ЛР №4 лише 15 варіантів.
# Як і в ЛР №1–3, номер даних обчислено циклічно в shared/student.py:
# (23 - 1) % 15 + 1 = 8.
from shared.student import DATA_VARIANT as VARIANT_NUMBER

CVE_PATTERN = re.compile(r"CVE-[0-9]{4}-[0-9]{4,}")

EXIT_OK = 0
EXIT_DATA_ERROR = 1
EXIT_USAGE_ERROR = 2


def cve_id_type(value: str) -> str:
    """Перевірити повний збіг ідентифікатора з шаблоном CVE."""
    if CVE_PATTERN.fullmatch(value) is None:
        raise argparse.ArgumentTypeError(
            f"некоректний ідентифікатор {value!r}, очікується CVE-РРРР-NNNN"
        )
    return value


def build_parser() -> argparse.ArgumentParser:
    """Створити парсер аргументів командного рядка."""
    parser = argparse.ArgumentParser(
        prog="python -m labs.lab04.main",
        description="Звіт про вразливість CVE з NVD CVE API 2.0.",
    )
    parser.add_argument(
        "--cve",
        required=True,
        type=cve_id_type,
        help="ідентифікатор, наприклад CVE-2021-44228",
    )
    parser.add_argument(
        "--input",
        type=Path,
        help="локальна відповідь NVD у JSON (без мережевих запитів)",
    )
    return parser


def load_response(path: Path) -> Any:
    """Прочитати локальну відповідь NVD з UTF-8 JSON-файла.

    Raises:
        OSError: файл не вдалося прочитати.
        UnicodeDecodeError: файл не в кодуванні UTF-8.
        json.JSONDecodeError: вміст не є коректним JSON.

    """
    with Path(path).open(encoding="utf-8") as file:
        return json.load(file)


def _valid_variant(value: Any) -> bool:
    """Чи є номер варіанта цілим числом 1..15, але не bool."""
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and 1 <= value <= 15
    )


def _error(message: str) -> None:
    """Вивести повідомлення про помилку у stderr."""
    print(f"Помилка: {message}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    """Запустити утиліту та повернути код завершення (0, 1 або 2)."""
    if not _valid_variant(VARIANT_NUMBER):
        _error("номер варіанта має бути цілим числом від 1 до 15")
        return EXIT_USAGE_ERROR

    args = build_parser().parse_args(argv)

    if args.input is not None:
        try:
            payload = load_response(args.input)
        except FileNotFoundError:
            _error(f"файл {args.input} не знайдено")
            return EXIT_DATA_ERROR
        except UnicodeDecodeError:
            _error(f"файл {args.input} не в кодуванні UTF-8")
            return EXIT_DATA_ERROR
        except json.JSONDecodeError as exc:
            _error(f"файл {args.input} містить некоректний JSON ({exc.msg})")
            return EXIT_DATA_ERROR
        except OSError:
            _error(f"не вдалося прочитати файл {args.input}")
            return EXIT_DATA_ERROR
    else:
        try:
            payload = api_client.fetch_response(args.cve)
        except api_client.ApiError as exc:
            _error(str(exc))
            return EXIT_DATA_ERROR

    try:
        record = analysis.extract_record(payload, args.cve)
        report = analysis.build_report(record, args.cve, VARIANT_NUMBER)
    except ValueError as exc:
        _error(f"некоректні дані відповіді: {exc}")
        return EXIT_DATA_ERROR

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
