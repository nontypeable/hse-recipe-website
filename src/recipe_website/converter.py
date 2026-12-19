from enum import StrEnum
from math import isfinite
from typing import ClassVar

from recipe_website.schemas import CatalogProduct


class Unit(StrEnum):
    GRAM = "g"
    KILOGRAM = "kg"
    PIECE = "piece"
    TABLESPOON = "tbsp"
    TEASPOON = "tsp"


class UnitConverter:
    "Конвертация количества продукта в граммы."

    ALIASES: ClassVar[dict[str, Unit]] = {
        "g": Unit.GRAM,
        "г": Unit.GRAM,
        "kg": Unit.KILOGRAM,
        "кг": Unit.KILOGRAM,
        "piece": Unit.PIECE,
        "шт": Unit.PIECE,
        "tbsp": Unit.TABLESPOON,
        "ст.л": Unit.TABLESPOON,
        "tsp": Unit.TEASPOON,
        "ч.л": Unit.TEASPOON,
    }

    def to_grams(self, product: CatalogProduct, amount: float, unit: str) -> float:

        if not isfinite(amount) or amount < 0:
            raise ValueError("некорректное количество продукта")

        normalized = "".join(unit.casefold().split()).rstrip(".")
        resolved_unit = self.ALIASES.get(normalized)

        if resolved_unit is None:
            raise ValueError(f"неизвестная единица измерения: {unit}")

        if resolved_unit == Unit.GRAM:
            return amount

        if resolved_unit == Unit.KILOGRAM:
            return amount * 1000

        factor = product.grams_per_unit.get(resolved_unit.value)

        if factor is None:
            raise ValueError(
                f"для продукта {product.name} не задан коэффициент конвертации {unit}"
            )

        return amount * factor
