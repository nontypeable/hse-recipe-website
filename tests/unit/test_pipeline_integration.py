from collections.abc import Sequence
from typing import TypeVar, cast

import pytest
from pydantic import BaseModel

from recipe_website.llm.pipeline import generate_recipes
from recipe_website.nutrition.calculator import nutrient_calculator
from recipe_website.products_catalog import load_catalog
from recipe_website.schemas import (
    DraftIngredient,
    ParsedProduct,
    ParsedProducts,
    RecipeDraft,
    RecipeDrafts,
    Target,
)

ModelT = TypeVar("ModelT", bound=BaseModel)


class ScriptedLLM:
    def __init__(self, responses: Sequence[BaseModel]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, object]] = []

    async def complete(
        self,
        *,
        system: str,
        user: str,
        response_model: type[ModelT],
        num_predict: int | None = None,
    ) -> ModelT:
        self.calls.append(
            {
                "system": system,
                "user": user,
                "response_model": response_model,
                "num_predict": num_predict,
            }
        )
        response = self._responses.pop(0)
        if not isinstance(response, response_model):
            raise TypeError(
                f"ожидался {response_model.__name__}, получен {type(response).__name__}"
            )
        return response


async def test_pipeline_uses_loaded_catalog_and_nutrition_calculator() -> None:
    llm = ScriptedLLM(
        [
            ParsedProducts(products=[ParsedProduct(name="Гречка сухая", grams=300)]),
            RecipeDrafts(
                recipes=[
                    RecipeDraft(
                        title="Гречка",
                        ingredients=[
                            DraftIngredient(product_id="core_buckwheat_dry", grams=100)
                        ],
                        steps=["Сварить"],
                        time_minutes=20,
                    )
                ]
            ),
        ]
    )

    result = await generate_recipes(
        "Гречка сухая 300 г",
        Target(kcal=346, protein=11.73),
        llm=llm,
        catalog=load_catalog(),
        nutrition=nutrient_calculator(),
        max_corrections=0,
    )

    assert len(result.recipes) == 1
    recipe = result.recipes[0]
    assert recipe.title == "Гречка"
    assert recipe.in_target is True
    assert recipe.totals.kcal == pytest.approx(346)
    assert recipe.totals.protein == pytest.approx(11.73)
    assert recipe.ingredients[0].macros.fiber == pytest.approx(10.3)


def _milkshake_llm(title: str) -> ScriptedLLM:
    return ScriptedLLM(
        [
            ParsedProducts(
                products=[
                    ParsedProduct(name="молоко", grams=300),
                    ParsedProduct(name="банан", grams=120),
                ]
            ),
            RecipeDrafts(
                recipes=[
                    RecipeDraft(
                        title=title,
                        ingredients=[
                            DraftIngredient(product_id="other_milk", grams=300),
                            DraftIngredient(product_id="other_banana", grams=120),
                        ],
                        steps=["Смешать в блендере"],
                        time_minutes=5,
                    )
                ]
            ),
        ]
    )


async def test_pantry_is_not_added_automatically() -> None:
    llm = _milkshake_llm("Молочный коктейль")

    result = await generate_recipes(
        "молоко 300 г, банан 1 шт",
        Target(kcal=263),
        llm=llm,
        catalog=load_catalog(),
        nutrition=nutrient_calculator(),
        max_corrections=0,
    )

    generation_user = cast(str, llm.calls[1]["user"])
    assert "other_salt" not in generation_user
    assert "other_black_pepper" not in generation_user
    assert "other_sugar" not in generation_user
    assert {product.id for product in result.available} == {
        "other_milk",
        "other_banana",
    }
    assert result.recipes[0].title == "Молочный коктейль"


async def test_nonsense_title_is_replaced_with_ingredients() -> None:
    llm = _milkshake_llm("Молочный кашель")

    result = await generate_recipes(
        "молоко 300 г, банан 1 шт",
        Target(kcal=263),
        llm=llm,
        catalog=load_catalog(),
        nutrition=nutrient_calculator(),
        max_corrections=0,
    )

    assert len(result.recipes) == 1
    assert "кашель" not in result.recipes[0].title.lower()
    assert result.recipes[0].title == "Молоко 2.5% и Банан"


async def test_explicit_pantry_product_stays_available() -> None:
    catalog = load_catalog()
    chicken = catalog.products["core_chicken_breast_raw"]
    llm = ScriptedLLM(
        [
            ParsedProducts(
                products=[
                    ParsedProduct(name="курица", grams=300),
                    ParsedProduct(name="соль", grams=5),
                ]
            ),
            RecipeDrafts(
                recipes=[
                    RecipeDraft(
                        title="Курица с солью",
                        ingredients=[
                            DraftIngredient(
                                product_id="core_chicken_breast_raw",
                                grams=100,
                            ),
                            DraftIngredient(product_id="other_salt", grams=1),
                        ],
                        steps=["Посолить и приготовить"],
                        time_minutes=15,
                    )
                ]
            ),
        ]
    )

    result = await generate_recipes(
        "курица 300 г, соль 5 г",
        Target(kcal=chicken.per_100g.kcal, protein=chicken.per_100g.protein),
        llm=llm,
        catalog=catalog,
        nutrition=nutrient_calculator(),
        max_corrections=0,
    )

    generation_user = cast(str, llm.calls[1]["user"])
    assert "other_salt | Соль | без ограничений" in generation_user
    assert "other_black_pepper" not in generation_user
    assert "other_sugar" not in generation_user
    assert any(product.id == "other_salt" for product in result.available)
