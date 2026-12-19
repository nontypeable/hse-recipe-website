"Формула расчета количества нутриента (гр) на заданную массу: X = x_per_100 * (M/100)."

from math import isfinite

from recipe_website.schemas import AvailableProduct, Macro


class nutrient_calculator:
    def macros_for(
        self,
        product: AvailableProduct,
        grams: float,
    ) -> Macro:
        if grams < 0 or not isfinite(grams):
            raise ValueError("масса должна быть конечным неотрицательным числом!")

        mass_norm = grams / 100

        return Macro(
            kcal=product.per_100g.kcal * mass_norm,
            protein=product.per_100g.protein * mass_norm,
            fat=product.per_100g.fat * mass_norm,
            carbs=product.per_100g.carbs * mass_norm,
            fiber=product.per_100g.fiber * mass_norm,
        )
