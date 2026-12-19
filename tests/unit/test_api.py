from typing import cast

import pytest
from fastapi.testclient import TestClient

from recipe_website.llm.client import LLMError
from recipe_website.llm.pipeline import PipelineError, RecipePipeline
from recipe_website.main import create_app, format_grams
from recipe_website.products_catalog import load_catalog
from recipe_website.schemas import (
    AvailableProduct,
    GenerationResult,
    Macro,
    Recipe,
    RecipeIngredient,
    Target,
)


class FakePipeline:
    def __init__(
        self,
        *,
        result: GenerationResult | None = None,
        error: Exception | None = None,
    ) -> None:
        self._result = result
        self._error = error

    async def generate(
        self,
        raw_products: str,
        target: Target,
        *,
        max_recipes: int = 5,
    ) -> GenerationResult:
        if self._error is not None:
            raise self._error
        if self._result is None:
            raise AssertionError("FakePipeline: не задан результат")
        return self._result


def _result() -> GenerationResult:
    catalog = load_catalog()
    chicken = catalog.products["core_chicken_breast_raw"]
    available = AvailableProduct(
        id=chicken.id,
        name=chicken.name,
        per_100g=chicken.per_100g,
        grams=200,
    )
    recipe = Recipe(
        title="Курица с гречкой",
        ingredients=[
            RecipeIngredient(
                product_id=chicken.id,
                name=chicken.name,
                grams=250,
                macros=Macro(kcal=300, protein=50, fat=5, carbs=0, fiber=0),
            )
        ],
        steps=["Нарезать", "Приготовить"],
        time_minutes=20,
        totals=Macro(kcal=300, protein=50, fat=5, carbs=0, fiber=0),
        in_target=True,
        deviation={"kcal": 0.0},
    )
    return GenerationResult(
        recipes=[recipe],
        warnings=["Тестовое предупреждение"],
        available=[available],
    )


def _client(pipeline: FakePipeline) -> TestClient:
    catalog = load_catalog()
    app = create_app(
        pipeline=cast(RecipePipeline, pipeline),
        catalog=catalog,
    )
    return TestClient(app)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(50.0, "50"), (0.1, "0.1"), (1.7, "1.7"), (0.04, "0")],
)
def test_format_grams(value: float, expected: str) -> None:
    assert format_grams(value) == expected


def test_index_renders_form() -> None:
    response = _client(FakePipeline(result=_result())).get("/")

    assert response.status_code == 200
    assert "Рецепты под цель по КБЖУ" in response.text
    assert 'name="products"' in response.text


def test_api_generate_returns_recipes_and_shopping() -> None:
    client = _client(FakePipeline(result=_result()))

    response = client.post(
        "/api/recipes",
        json={
            "products": "курица 200 г",
            "target": {"kcal": 300, "protein": 50},
            "max_recipes": 2,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["warnings"] == ["Тестовое предупреждение"]
    assert payload["recipes"][0]["title"] == "Курица с гречкой"
    assert payload["recipes"][0]["shopping"] == [
        {
            "product_id": "core_chicken_breast_raw",
            "name": "Куриная грудка сырая без кожи",
            "missing_grams": 50.0,
        }
    ]


def test_api_generate_rejects_empty_products() -> None:
    client = _client(FakePipeline(result=_result()))

    response = client.post(
        "/api/recipes",
        json={"products": "", "target": {"kcal": 300}},
    )

    assert response.status_code == 422


def test_api_generate_reports_pipeline_error() -> None:
    client = _client(FakePipeline(error=PipelineError("Список продуктов пуст")))

    response = client.post(
        "/api/recipes",
        json={"products": "   ", "target": {"kcal": 300}},
    )

    assert response.status_code == 400
    assert "Список продуктов пуст" in response.json()["detail"]


def test_api_generate_reports_llm_error() -> None:
    client = _client(FakePipeline(error=LLMError("Ollama недоступна")))

    response = client.post(
        "/api/recipes",
        json={"products": "курица 200 г", "target": {"kcal": 300}},
    )

    assert response.status_code == 502
    assert "Ollama недоступна" in response.json()["detail"]


def test_form_generate_renders_recipe() -> None:
    client = _client(FakePipeline(result=_result()))

    response = client.post(
        "/recipes",
        data={
            "products": "курица 200 г",
            "kcal": "300",
            "protein": "50",
            "fat": "",
            "carbs": "",
            "max_recipes": "2",
        },
    )

    assert response.status_code == 200
    assert "Курица с гречкой" in response.text
    assert "Тестовое предупреждение" in response.text
    assert "Что докупить" not in response.text
    assert 'value="2"' in response.text


def test_form_keeps_max_recipes_and_accepts_up_to_ten() -> None:
    client = _client(FakePipeline(result=_result()))

    response = client.post(
        "/recipes",
        data={
            "products": "курица 200 г",
            "kcal": "300",
            "protein": "",
            "fat": "",
            "carbs": "",
            "max_recipes": "5",
        },
    )

    assert response.status_code == 200
    assert 'value="5"' in response.text


@pytest.mark.parametrize("value", ["0", "11", "abc"])
def test_form_rejects_invalid_max_recipes(value: str) -> None:
    client = _client(FakePipeline(result=_result()))

    response = client.post(
        "/recipes",
        data={
            "products": "курица 200 г",
            "kcal": "300",
            "protein": "",
            "fat": "",
            "carbs": "",
            "max_recipes": value,
        },
    )

    assert response.status_code == 200
    assert "Количество рецептов: введите целое число от 1 до 10" in response.text


def test_api_accepts_ten_recipes_and_rejects_eleven() -> None:
    client = _client(FakePipeline(result=_result()))

    ok = client.post(
        "/api/recipes",
        json={"products": "курица", "target": {"kcal": 300}, "max_recipes": 10},
    )
    too_many = client.post(
        "/api/recipes",
        json={"products": "курица", "target": {"kcal": 300}, "max_recipes": 11},
    )

    assert ok.status_code == 200
    assert too_many.status_code == 422


@pytest.mark.parametrize(
    ("field", "value", "expected"),
    [
        ("kcal", "", "Укажите хотя бы одну цель"),
        ("kcal", "abc", "Калории: введите число"),
        ("kcal", "-10", "Калории: значение должно быть положительным"),
    ],
)
def test_form_validation_errors_are_shown(
    field: str,
    value: str,
    expected: str,
) -> None:
    client = _client(FakePipeline(result=_result()))

    data = {
        "products": "курица 200 г",
        "kcal": "",
        "protein": "",
        "fat": "",
        "carbs": "",
        "max_recipes": "2",
    }
    data[field] = value

    response = client.post("/recipes", data=data)

    assert response.status_code == 200
    assert expected in response.text
