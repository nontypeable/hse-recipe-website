import pytest

from recipe_website.schemas import (
    AvailableProduct,
    CatalogMacro,
    CatalogProduct,
    DraftIngredient,
)
from recipe_website.shopping import calculate_shopping_list


@pytest.fixture
def catalog() -> dict[str, CatalogProduct]:
    return {
        "rice": CatalogProduct(
            id="rice",
            name="Рис",
            per_100g=CatalogMacro(
                kcal=350,
                protein=7,
                fat=1,
                carbs=75,
                fiber=2,
            ),
        ),
        "salt": CatalogProduct(
            id="salt",
            name="Соль",
            per_100g=CatalogMacro(
                kcal=0,
                protein=0,
                fat=0,
                carbs=0,
                fiber=0,
            ),
            pantry=True,
        ),
    }


@pytest.mark.parametrize(
    ("required", "available_grams", "expected"),
    [
        (200, 100, 100),
        (100, 100, 0),
        (50, 100, 0),
        (200, None, 0),
    ],
)
def test_shopping_list(
    catalog: dict[str, CatalogProduct],
    required: float,
    available_grams: float | None,
    expected: float,
) -> None:
    available = {
        "rice": AvailableProduct(
            id="rice",
            name="Рис",
            per_100g=catalog["rice"].per_100g,
            grams=available_grams,
        )
    }

    ingredients = [DraftIngredient(product_id="rice", grams=required)]

    result = calculate_shopping_list(ingredients, available, catalog)

    if expected == 0:
        assert result == []
    else:
        assert len(result) == 1
        assert result[0].product_id == "rice"
        assert result[0].name == "Рис"
        assert result[0].missing_grams == expected


def test_duplicate_ingredients(
    catalog: dict[str, CatalogProduct],
) -> None:
    ingredients = [
        DraftIngredient(product_id="rice", grams=100),
        DraftIngredient(product_id="rice", grams=150),
    ]

    result = calculate_shopping_list(ingredients, {}, catalog)

    assert len(result) == 1
    assert result[0].missing_grams == 250


def test_pantry(
    catalog: dict[str, CatalogProduct],
) -> None:
    ingredients = [DraftIngredient(product_id="salt", grams=5)]

    assert calculate_shopping_list(ingredients, {}, catalog) == []


def test_unknown_product(
    catalog: dict[str, CatalogProduct],
) -> None:
    ingredients = [DraftIngredient(product_id="unknown", grams=100)]

    with pytest.raises(ValueError):
        calculate_shopping_list(ingredients, {}, catalog)
