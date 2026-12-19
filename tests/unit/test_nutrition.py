"""Тесты отвечают за проверку корректности работы калькулятора количества грамм нутриента при различных входных значениях."""

import pytest

from recipe_website.nutrition.calculator import nutrient_calculator
from recipe_website.schemas import AvailableProduct, Macro, Target


@pytest.fixture
def calculator() -> nutrient_calculator:
    "Создание объекта калькулятора для тестов."
    return nutrient_calculator()


@pytest.fixture
def product() -> AvailableProduct:
    "Создание объекта продукта для тестов."
    return AvailableProduct(
        id="mashed_potatoes",
        name="Картофельное пюре",
        per_100g=Macro(
            kcal=90,
            protein=2,
            fat=0.5,
            carbs=18,
            fiber=3,
        ),
    )


@pytest.mark.parametrize(
    ("grams", "expected"),
    [
        (100, (90, 2, 0.5, 18, 3)),
        (150, (135, 3, 0.75, 27, 4.5)),
        (25, (22.5, 0.5, 0.125, 4.5, 0.75)),
        (0, (0, 0, 0, 0, 0)),
    ],
)
def test_macros_for(
    calculator: nutrient_calculator,
    product: AvailableProduct,
    grams: float,
    expected: tuple[float, float, float, float, float],
) -> None:
    "Тест на работу калькулятора с различными допустмыми значениями."
    result = calculator.macros_for(product, grams)

    actual = (
        result.kcal,
        result.protein,
        result.fat,
        result.carbs,
        result.fiber,
    )

    assert actual == pytest.approx(
        expected
    )  # для обработки погрешностей линейных операций с плавающей точкой


def test_macros_for_without_fiber(
    calculator: nutrient_calculator,
    product: AvailableProduct,
) -> None:
    "Тест на необязательность клетчатки."
    product_without_fiber = product.model_copy(
        update={
            "per_100g": Macro(
                kcal=90,
                protein=2,
                fat=0.5,
                carbs=18,
            )
        }
    )

    result = calculator.macros_for(product_without_fiber, 100)

    assert result.fiber is None
    assert result.kcal == pytest.approx(90)


@pytest.mark.parametrize(
    "grams",
    [
        -100.0,
        float("inf"),
        float("-inf"),
        float("nan"),
    ],
)
def test_macros_for_invalid_grams(
    calculator: nutrient_calculator,
    product: AvailableProduct,
    grams: float,
) -> None:
    "Тест на работу калькулятора с различными недопустимыми значениями."
    with pytest.raises(
        ValueError, match="масса должна быть конечным неотрицательным числом!"
    ):
        calculator.macros_for(product, grams)


@pytest.mark.parametrize(
    ("kcal", "expected_deviation", "expected_in_target"),
    [
        (500, 0, True),
        (450, -10, True),
        (550, 10, True),
        (440, -12, False),
        (560, 12, False),
    ],
)
def test_check_target(
    calculator: nutrient_calculator,
    kcal: float,
    expected_deviation: float,
    expected_in_target: bool,
) -> None:
    "Тест соответствия отклонения заданному."
    totals = Macro(kcal=kcal)
    target = Target(kcal=500)

    result = calculator.check_target(totals, target)

    assert result.in_target is expected_in_target
    assert result.deviation["kcal"] == pytest.approx(expected_deviation)
