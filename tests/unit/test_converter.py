"""Тесты конвертации единиц измерения в граммы."""

import pytest

from recipe_website.converter import UnitConverter
from recipe_website.schemas import CatalogMacro, CatalogProduct


@pytest.fixture
def converter() -> UnitConverter:
    return UnitConverter()


@pytest.fixture
def product() -> CatalogProduct:
    return CatalogProduct(
        id="test_product",
        name="Тестовый продукт",
        per_100g=CatalogMacro(
            kcal=90,
            protein=2,
            fat=0.5,
            carbs=18,
            fiber=3,
        ),
        grams_per_unit={
            "piece": 100,
            "tbsp": 15,
            "tsp": 5,
        },
    )


@pytest.mark.parametrize(
    ("amount", "unit", "expected"),
    [
        (150, "g", 150),
        (150, "г", 150),
        (0.5, "kg", 500),
        (0.5, "КГ", 500),
        (2, "piece", 200),
        (2, "ШТ.", 200),
        (3, "tbsp", 45),
        (3, "ст. л.", 45),
        (2, "tsp", 10),
        (2, "ч.л.", 10),
        (1.5, "piece", 150),
        (0, "g", 0),
    ],
)
def test_to_grams(
    converter: UnitConverter,
    product: CatalogProduct,
    amount: float,
    unit: str,
    expected: float,
) -> None:
    result = converter.to_grams(product, amount, unit)

    assert result == pytest.approx(expected)


@pytest.mark.parametrize("unit", ["ml", "unknown", ""])
def test_unknown_unit(
    converter: UnitConverter, product: CatalogProduct, unit: str
) -> None:
    with pytest.raises(ValueError, match="неизвестная единица измерения"):
        converter.to_grams(product, 10, unit)


@pytest.mark.parametrize("unit", ["piece", "tbsp", "tsp"])
def test_missing_conversion_factor(
    converter: UnitConverter, product: CatalogProduct, unit: str
) -> None:
    product_without_units = product.model_copy(update={"grams_per_unit": {}})

    with pytest.raises(ValueError, match="не задан коэффициент конвертации"):
        converter.to_grams(product_without_units, 2, unit)


@pytest.mark.parametrize(
    "amount",
    [
        -1.0,
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_invalid_amount(
    converter: UnitConverter, product: CatalogProduct, amount: float
) -> None:
    with pytest.raises(ValueError, match="некорректное количество продукта"):
        converter.to_grams(product, amount, "g")
