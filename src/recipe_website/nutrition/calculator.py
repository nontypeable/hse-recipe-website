"Формула расчета количества нутриента (гр) на заданную массу: X = x_per_100 * (M/100)."

from math import isfinite

from recipe_website.schemas import (
    AvailableProduct,
    Macro,
    Target,
    TargetCheck,
)


class nutrient_calculator:
    def macros_for(
        self,
        product: AvailableProduct,
        grams: float,
    ) -> Macro:
        "Калькулятор расчета количества нутриента (в гр) на заданную массу."
        if grams < 0 or not isfinite(grams):
            raise ValueError("масса должна быть конечным неотрицательным числом!")

        mass_norm = grams / 100
        fiber = (
            None
            if product.per_100g.fiber is None
            else product.per_100g.fiber * mass_norm
        )

        return Macro(
            kcal=product.per_100g.kcal * mass_norm,
            protein=product.per_100g.protein * mass_norm,
            fat=product.per_100g.fat * mass_norm,
            carbs=product.per_100g.carbs * mass_norm,
            fiber=fiber,
        )

    def check_target(
        self, totals: Macro, target: Target, tolerance_pct: float = 10.0
    ) -> TargetCheck:
        "Проверка соответствия пищевой ценности заданным параметрам."
        if not isfinite(tolerance_pct) or tolerance_pct <= 0:
            raise ValueError(
                "допустимое отклонение должно быть положительным и конечным!"
            )

        actual = {
            "kcal": totals.kcal,
            "protein": totals.protein,
            "fat": totals.fat,
            "carbs": totals.carbs,
        }

        deviation: dict[str, float] = {}

        for key, goal in target.specified().items():
            deviation[key] = (actual[key] - goal) / goal * 100

        return TargetCheck(
            in_target=all(abs(value) <= tolerance_pct for value in deviation.values()),
            deviation=deviation,
        )
