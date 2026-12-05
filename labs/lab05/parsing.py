"""Розбір HTML-сторінок: картки спостережень → первинні записи."""

from pathlib import Path

import pandas as pd
from bs4 import BeautifulSoup, Tag

PAGE_FILES = ("page_1.html", "page_2.html")
CONTAINER_SELECTOR = "main#measurements"
CARD_SELECTOR = "main#measurements article.measurement"
RAW_COLUMNS = [
    "source_file",
    "card_index",
    "record_id",
    "observed_at",
    "group",
    "x",
    "y",
]


class PageStructureError(Exception):
    """На сторінці немає контейнера або карток спостережень."""


def _field_text(card: Tag, selector: str) -> str:
    """Текст першого елемента в межах картки або "" за його відсутності."""
    element = card.select_one(selector)
    if element is None:
        return ""
    return element.get_text(" ", strip=True)


def _attribute(element: Tag | None, name: str) -> str:
    """Значення атрибута як рядок без крайніх пробілів або ""."""
    if element is None:
        return ""
    value = element.get(name)
    if value is None:
        return ""
    if isinstance(value, list):  # багатозначні атрибути на кшталт class
        value = " ".join(value)
    return value.strip()


def parse_page(html: str, source_file: str) -> list[dict[str, object]]:
    """Перетворити текст HTML на список первинних записів.

    Шукаються лише картки ``article.measurement`` усередині
    ``main#measurements``; службові елементи поза контейнером
    ігноруються. Усі поля, крім ``card_index``, залишаються рядками
    (з десятковими комами та позначками пропусків). Відсутнє поле
    зберігається як порожній рядок. Функція не читає файлів і не
    перетворює чисел.

    Raises:
        PageStructureError: немає контейнера або в ньому немає карток.

    """
    soup = BeautifulSoup(html, "html.parser")
    if soup.select_one(CONTAINER_SELECTOR) is None:
        raise PageStructureError(
            f"{source_file}: не знайдено контейнер {CONTAINER_SELECTOR}"
        )
    cards = soup.select(CARD_SELECTOR)
    if not cards:
        raise PageStructureError(
            f"{source_file}: у контейнері немає карток article.measurement"
        )

    records = []
    for index, card in enumerate(cards, start=1):
        records.append(
            {
                "source_file": source_file,
                "card_index": index,
                "record_id": _attribute(card, "data-id"),
                "observed_at": _attribute(card.select_one("time"), "datetime"),
                "group": _field_text(card, ".group"),
                "x": _field_text(card, ".x"),
                "y": _field_text(card, ".y"),
            }
        )
    return records


def load_raw_table(input_dir: Path) -> pd.DataFrame:
    """Прочитати page_1.html і page_2.html (UTF-8) та скласти таблицю.

    Порядок рядків: спочатку картки першої сторінки, потім другої.

    Raises:
        FileNotFoundError: немає одного з файлів.
        UnicodeDecodeError: файл не в кодуванні UTF-8.
        PageStructureError: неправильна структура сторінки.

    """
    records: list[dict[str, object]] = []
    for name in PAGE_FILES:
        html = (Path(input_dir) / name).read_text(encoding="utf-8")
        records.extend(parse_page(html, name))
    return pd.DataFrame(records, columns=RAW_COLUMNS)
