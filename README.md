# HSE Recipe Website

Учебный проект: генератор блюд под цель по КБЖУ из продуктов, которые есть под рукой.

Пользователь вводит список продуктов и цель (калории и/или Б/Ж/У на одно блюдо), а приложение возвращает несколько рецептов, которые из этих продуктов можно приготовить и которые попадают в цель (±10%).

Идея: LLM локально через [Ollama](https://ollama.com) придумывает блюда и шаги приготовления, а Python считает КБЖУ по базе продуктов и проверяет попадание в цель.

## Статус

Репозиторий подготовлен: настроены зависимости, линтеры, pre-commit, mypy, тесты и CI. В коде пока только минимальный скелет приложения и проверка `/health`.

## Требования

- Python 3.15 или новее;
- [uv](https://docs.astral.sh/uv/);
- [Ollama](https://ollama.com) и модель (по умолчанию `qwen3:8b`) — для работы генерации.

## Установка

```bash
git clone git@github.com:nontypeable/hse-recipe-website.git
cd hse-recipe-website
uv sync --all-groups
cp .env.example .env
```

Для локальной работы с LLM:

```bash
ollama pull qwen3:8b
ollama serve
```

## Запуск

```bash
uv run uvicorn recipe_website.main:app --reload
```

Приложение будет доступно на <http://127.0.0.1:8000>, проверка живости — на `/health`.

## Разработка

```bash
# Линтеры и форматирование (то же, что в CI)
uv run pre-commit run --all-files

# Типы
uv run mypy --no-incremental .

# Тесты с покрытием
uv run pytest --cov=src --cov-branch --cov-report=term-missing
```

Установить pre-commit-хуки:

```bash
uv run pre-commit install
```

Переменные окружения описаны в `.env.example`:

| Переменная      | Значение по умолчанию      | Назначение           |
| --------------- | -------------------------- | -------------------- |
| `OLLAMA_URL`    | `http://localhost:11434`   | Адрес Ollama         |
| `OLLAMA_MODEL`  | `qwen3:8b`                 | Модель для генерации |

## CI

Workflow `.github/workflows/ci.yml` запускается на push в `main` и на pull request:

- **Quality** — проверка lock-файла, pre-commit (ruff и базовые хуки), mypy;
- **Tests** — pytest с покрытием, артефакты `coverage.xml` и `htmlcov/`;
- **Dependency Security** — `uv audit --locked`;
- **CI Success** — обязательный чек, проходит только если все джобы выше зелёные.

## Структура

```text
.
├── .github/workflows/ci.yml   # CI
├── src/recipe_website/        # пакет приложения
│   ├── config.py              # настройки из окружения/.env
│   └── main.py                # FastAPI-приложение
└── tests/unit/                # unit-тесты
```

## Как это устроено

```mermaid
flowchart TD
    input["Продукты + цель КБЖУ"] --> parse["LLM: парсинг ввода"]
    parse --> match["Python: матчинг с базой продуктов"]
    match --> gen["LLM: 5–8 черновиков блюд"]
    gen --> check["Python: КБЖУ, наличие, цель ±10%"]
    check -->|мимо| fix["LLM: коррекция граммовок (до 2 раундов)"]
    fix --> check
    check -->|в цели| out["Карточки рецептов"]
```
