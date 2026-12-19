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
    RecipeTitle,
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


def _milkshake_llm(
    title: str,
    extra_responses: Sequence[BaseModel] = (),
) -> ScriptedLLM:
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
            *extra_responses,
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


async def test_nonsense_title_is_rewritten_by_llm() -> None:
    llm = _milkshake_llm(
        "Молочный кашель",
        [RecipeTitle(title="Молочный коктейль с бананом")],
    )

    result = await generate_recipes(
        "молоко 300 г, банан 1 шт",
        Target(kcal=263),
        llm=llm,
        catalog=load_catalog(),
        nutrition=nutrient_calculator(),
        max_corrections=0,
    )

    assert len(result.recipes) == 1
    assert result.recipes[0].title == "Молочный коктейль с бананом"
    assert len(llm.calls) == 3
    title_user = cast(str, llm.calls[2]["user"])
    assert "Ингредиенты:" in title_user


async def test_bad_title_falls_back_to_clean_ingredient_dish_name() -> None:
    llm = _milkshake_llm(
        "Молочный кашель",
        [RecipeTitle(title="Молочный кашель")],
    )

    result = await generate_recipes(
        "молоко 300 г, банан 1 шт",
        Target(kcal=263),
        llm=llm,
        catalog=load_catalog(),
        nutrition=nutrient_calculator(),
        max_corrections=0,
    )

    assert result.recipes[0].title == "Молоко с бананом"


async def test_common_dish_word_title_is_not_rewritten() -> None:
    llm = _milkshake_llm("Молочный пудинг с бананом")

    result = await generate_recipes(
        "молоко 300 г, банан 1 шт",
        Target(kcal=263),
        llm=llm,
        catalog=load_catalog(),
        nutrition=nutrient_calculator(),
        max_corrections=0,
    )

    assert result.recipes[0].title == "Молочный пудинг с бананом"
    assert len(llm.calls) == 2


async def test_catalog_descriptor_in_title_is_rewritten() -> None:
    catalog = load_catalog()
    chicken = catalog.products["core_chicken_breast_raw"]
    potato = catalog.products["veg_potato"]
    target_kcal = chicken.per_100g.kcal + potato.per_100g.kcal
    target_protein = chicken.per_100g.protein + potato.per_100g.protein
    llm = ScriptedLLM(
        [
            ParsedProducts(
                products=[
                    ParsedProduct(name="курица", grams=300),
                    ParsedProduct(name="картофель", grams=300),
                ]
            ),
            RecipeDrafts(
                recipes=[
                    RecipeDraft(
                        title="Куриная грудка без кожи и картофель",
                        ingredients=[
                            DraftIngredient(
                                product_id="core_chicken_breast_raw",
                                grams=100,
                            ),
                            DraftIngredient(product_id="veg_potato", grams=100),
                        ],
                        steps=["Приготовить"],
                        time_minutes=30,
                    )
                ]
            ),
            RecipeTitle(title="Куриная грудка с картофелем"),
        ]
    )

    result = await generate_recipes(
        "курица 300 г, картофель 300 г",
        Target(kcal=target_kcal, protein=target_protein),
        llm=llm,
        catalog=catalog,
        nutrition=nutrient_calculator(),
        max_corrections=0,
    )

    assert result.recipes[0].title == "Куриная грудка с картофелем"
    assert len(llm.calls) == 3


async def test_duplicate_recipes_are_removed_and_draft_count_follows_request() -> None:
    llm = ScriptedLLM(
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
                        title="Молочный коктейль",
                        ingredients=[
                            DraftIngredient(product_id="other_milk", grams=300),
                            DraftIngredient(product_id="other_banana", grams=120),
                        ],
                        steps=["Смешать"],
                        time_minutes=5,
                    ),
                    RecipeDraft(
                        title="Молочный коктейль",
                        ingredients=[
                            DraftIngredient(product_id="other_milk", grams=280),
                            DraftIngredient(product_id="other_banana", grams=110),
                        ],
                        steps=["Взбить"],
                        time_minutes=5,
                    ),
                ]
            ),
        ]
    )

    result = await generate_recipes(
        "молоко 300 г, банан 1 шт",
        Target(kcal=263),
        llm=llm,
        catalog=load_catalog(),
        nutrition=nutrient_calculator(),
        max_recipes=5,
        max_corrections=0,
    )

    assert len(result.recipes) == 1
    generation_user = cast(str, llm.calls[1]["user"])
    assert "Придумай 6 блюд." in generation_user


async def test_mismatched_title_and_steps_recipe_is_dropped() -> None:
    catalog = load_catalog()
    buckwheat = catalog.products["core_buckwheat_dry"]
    sugar = catalog.products["other_sugar"]
    target_kcal = buckwheat.per_100g.kcal + sugar.per_100g.kcal * 0.1
    target_protein = buckwheat.per_100g.protein + sugar.per_100g.protein * 0.1
    llm = ScriptedLLM(
        [
            ParsedProducts(
                products=[
                    ParsedProduct(name="гречка", grams=200),
                    ParsedProduct(name="сахар", grams=50),
                ]
            ),
            RecipeDrafts(
                recipes=[
                    RecipeDraft(
                        title="Сахарный крем",
                        ingredients=[
                            DraftIngredient(
                                product_id="core_buckwheat_dry",
                                grams=100,
                            ),
                            DraftIngredient(product_id="other_sugar", grams=10),
                        ],
                        steps=["Промойте гречку и сварите"],
                        time_minutes=20,
                    )
                ]
            ),
        ]
    )

    result = await generate_recipes(
        "гречка 200 г, сахар 50 г",
        Target(kcal=target_kcal, protein=target_protein),
        llm=llm,
        catalog=catalog,
        nutrition=nutrient_calculator(),
        max_corrections=0,
    )

    assert result.recipes == []
    assert "Не удалось подобрать блюда" in result.warnings[-1]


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
