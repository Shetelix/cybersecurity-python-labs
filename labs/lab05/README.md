# ЛР №5 — Парсинг HTML та аналіз даних (BeautifulSoup, pandas, NumPy, SciPy)

Студент: Шетеля Дмитро Максимович, КБ-209, варіант 23
(дані варіанта 8, бо `(23 - 1) % 15 + 1 = 8`).

**Варіант 8 — спортивні тренування.** Одиниця спостереження — тренування;
`x` — тривалість, хв; `y` — витрати енергії, ккал. Відбір: `y >= 500` ккал.

## Структура

| Файл | Відповідальність |
|---|---|
| `parsing.py` | `parse_page(html, source_file)`: HTML → первинні записи; читання UTF-8 |
| `analysis.py` | очищення, дублікати, групові зведення, NumPy, кореляція Пірсона |
| `main.py` | аргументи, порядок виконання, запис файлів, коди завершення |
| `data/variant_08/` | `page_1.html`, `page_2.html` свого варіанта |
| `results/run_01/` | один комплект результатів |
| `tests/test_pipeline.py` | pytest-сценарії |

## Встановлення

```powershell
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Запуск

```powershell
python -m labs.lab05.main --input-dir labs/lab05/data/variant_08 --output-dir labs/lab05/results/run_01
```

Каталог результатів має бути новим або порожнім; непорожній каталог не
перезаписується. Код завершення `0` — успіх, `1` — відсутній файл,
неправильний UTF-8 чи структура сторінки, помилка запису або обчислення,
немає придатних рядків; `2` — неправильні аргументи.

## Вихідні файли

- `clean.csv` — придатні рядки без повторів (`observed_at` як YYYY-MM-DD,
  пропущений `y` — порожня комірка);
- `rejected.csv` — первинні поля відхилених рядків і колонка `reason`;
- `group_summary.csv` — `group, rows, known_y, missing_y, mean_y, median_y, above_count`;
- `summary.json` — варіант, поріг, показники якості, середнє та стандартне
  відхилення (`ddof=0`), кореляція загалом і по групах.

## Перевірки

```powershell
python -m pytest labs/lab05/tests -q
ruff check labs/lab05
ruff format --check labs/lab05
```
