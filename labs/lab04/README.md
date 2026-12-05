# ЛР №4 — NVD Web API та автоматизоване тестування

Студент: Шетеля Дмитро Максимович, КБ-209, варіант 23
(дані варіанта 8, бо `(23 - 1) % 15 + 1 = 8`).

**Правило варіанта 8:** `baseScore >= 9.0` і `cvssData.scope == "CHANGED"`
у тій самій вибраній оцінці CVSS v3.1 → `review`, інакше `other`.
`scope = CHANGED` означає, що успішна атака виходить за межі вразливого
компонента та впливає на ресурси іншої зони безпеки.

## Структура

| Файл | Відповідальність |
|---|---|
| `api_client.py` | заголовки та один GET-запит до NVD, помилки → `ApiError` |
| `analysis.py` | перевірка JSON, вибір оцінки, правило варіанта (без I/O) |
| `main.py` | CLI, читання файла, коди завершення, вивід JSON |
| `data/nvd_sample.json` | синтетична відповідь для офлайн-запуску |
| `tests/` | pytest-тести з підміною мережі |

## Встановлення

```powershell
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Запуск

```powershell
# офлайн, без мережі
python -m labs.lab04.main --cve CVE-2099-10001 --input labs/lab04/data/nvd_sample.json
# один запит до NVD (ключ необов'язковий, береться з NVD_API_KEY)
python -m labs.lab04.main --cve CVE-2021-44228
```

Коди завершення: `0` — звіт сформовано (зокрема `not_found` та
`insufficient_data`), `1` — помилка мережі, файла чи даних,
`2` — некоректні аргументи або номер варіанта.

## Перевірки

```powershell
python -m pytest labs/lab04/tests -q
ruff check labs/lab04
ruff format --check labs/lab04
```

Тести не звертаються до мережі: автоматична фікстура в `conftest.py`
видаляє `NVD_API_KEY` і блокує `requests.sessions.Session.request`,
а `requests.get` підмінюється в модулі `api_client`.
