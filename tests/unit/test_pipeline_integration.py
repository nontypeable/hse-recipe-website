from collections.abc import Sequence
from typing import TypeVar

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

    async def complete(
        self,
        *,
        system: str,
        user: str,
        response_model: type[ModelT],
        num_predict: int | None = None,
    ) -> ModelT:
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
