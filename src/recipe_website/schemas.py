from collections.abc import Sequence
from math import isfinite
from typing import Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MACRO_KEYS: tuple[str, ...] = ("kcal", "protein", "fat", "carbs")
MACRO_LABELS: dict[str, str] = {
    "kcal": "калории",
    "protein": "белки",
    "fat": "жиры",
    "carbs": "углеводы",
}


class Macro(BaseModel):
    model_config = ConfigDict(frozen=True)

    kcal: float = Field(default=0.0, ge=0)
    protein: float = Field(default=0.0, ge=0)
    fat: float = Field(default=0.0, ge=0)
    carbs: float = Field(default=0.0, ge=0)
    fiber: float | None = Field(
        default=None, ge=0
    )  # клетчатка не основной параметр для расчета
    # нутриентов, иногда информации о ней не найти, поэтому добавлю параметр как необязательный


class CatalogMacro(Macro):
    "Пищевая ценность продукта в каталоге на 100 граммов."

    kcal: float = Field(ge=0, allow_inf_nan=False)
    protein: float = Field(ge=0, allow_inf_nan=False)
    fat: float = Field(ge=0, allow_inf_nan=False)
    carbs: float = Field(ge=0, allow_inf_nan=False)
    fiber: float = Field(ge=0, allow_inf_nan=False)


class CatalogProduct(BaseModel):
    "Продукт, хранящийся в каталоге."

    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    per_100g: CatalogMacro
    grams_per_unit: dict[str, float] = Field(default_factory=dict)
    pantry: bool = False
    aliases: list[str] = Field(default_factory=list)

    @field_validator("grams_per_unit")
    @classmethod
    def validate_units(cls, units: dict[str, float]) -> dict[str, float]:
        "Проверка допустимости единиц измерения."

        allowed_units = {"piece", "tbsp", "tsp"}

        for unit, grams in units.items():
            if unit not in allowed_units:
                raise ValueError(f"неизвестная единица измерения: {unit}")

            if not isfinite(grams) or grams <= 0:
                raise ValueError(
                    f"масса единицы {unit} должна быть положительной и конечной"
                )

        return units


class Target(BaseModel):
    model_config = ConfigDict(frozen=True)

    kcal: float | None = Field(default=None, gt=0)
    protein: float | None = Field(default=None, gt=0)
    fat: float | None = Field(default=None, gt=0)
    carbs: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def _require_at_least_one_metric(self) -> Self:
        if all(
            value is None for value in (self.kcal, self.protein, self.fat, self.carbs)
        ):
            raise ValueError(
                "Укажите хотя бы одну цель: калории, белки, жиры или углеводы"
            )
        return self

    def specified(self) -> dict[str, float]:
        result: dict[str, float] = {}
        if self.kcal is not None:
            result["kcal"] = self.kcal
        if self.protein is not None:
            result["protein"] = self.protein
        if self.fat is not None:
            result["fat"] = self.fat
        if self.carbs is not None:
            result["carbs"] = self.carbs
        return result


class AvailableProduct(BaseModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    per_100g: Macro
    grams: float | None = Field(
        default=None,
        gt=0,
        description="Сколько граммов продукта есть; None — без ограничений",
    )
    pantry: bool = Field(
        default=False,
        description="Базовый продукт (соль, масло, специи), который есть без ограничений",
    )
    aliases: list[str] = Field(
        default_factory=list,
        description="Дополнительные названия продукта",
    )


class ParsedProduct(BaseModel):
    name: str = Field(min_length=1, description="Название продукта на русском")
    grams: float = Field(gt=0, description="Количество в граммах")


class ParsedProducts(BaseModel):
    products: list[ParsedProduct]


class DraftIngredient(BaseModel):
    product_id: str = Field(min_length=1, description="id продукта из списка доступных")
    grams: float = Field(gt=0, description="Количество в граммах")


class RecipeDraft(BaseModel):
    title: str = Field(min_length=1, description="Название блюда на русском")
    ingredients: list[DraftIngredient] = Field(min_length=1)
    steps: list[str] = Field(min_length=1, description="Короткие шаги приготовления")
    time_minutes: int = Field(gt=0, le=600, description="Время приготовления в минутах")


class RecipeDrafts(BaseModel):
    recipes: list[RecipeDraft]


class RecipeTitle(BaseModel):
    title: str = Field(min_length=1, max_length=80)


class RecipeCorrection(BaseModel):
    ingredients: list[DraftIngredient] = Field(min_length=1)


class RecipeIngredient(BaseModel):
    product_id: str
    name: str
    grams: float = Field(gt=0)
    macros: Macro


class TargetCheck(BaseModel):
    in_target: bool
    deviation: dict[str, float] = Field(
        default_factory=dict,
        description="Отклонение в процентах по каждой заданной метрике; плюс — перебор",
    )


class Recipe(BaseModel):
    title: str
    ingredients: list[RecipeIngredient]
    steps: list[str]
    time_minutes: int
    totals: Macro
    in_target: bool
    deviation: dict[str, float] = Field(default_factory=dict)


class GenerationResult(BaseModel):
    recipes: list[Recipe]
    warnings: list[str] = Field(default_factory=list)
    available: list[AvailableProduct] = Field(default_factory=list)


class ProductCatalog(Protocol):
    def all_products(self) -> Sequence[AvailableProduct]: ...

    def resolve(self, name: str, grams: float) -> AvailableProduct | None: ...


class NutritionEvaluator(Protocol):
    def macros_for(self, product: AvailableProduct, grams: float) -> Macro: ...

    def check_target(
        self,
        totals: Macro,
        target: Target,
        tolerance_pct: float = 10.0,
    ) -> TargetCheck: ...


class ProductsFile(BaseModel):
    "Структура YAML-файла с продуктами."

    products: list[CatalogProduct]


class ShoppingItem(BaseModel):
    "Недостающий продукт."

    product_id: str
    name: str
    missing_grams: float = Field(gt=0)


class RecipeWithShopping(Recipe):
    "Рецепт со списком недостающих продуктов."

    shopping: list[ShoppingItem] = Field(default_factory=list)


class GenerationResponse(BaseModel):
    "Ответ API с рецептами и предупреждениями."

    recipes: list[RecipeWithShopping]
    warnings: list[str] = Field(default_factory=list)
