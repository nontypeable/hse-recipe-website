from collections.abc import Mapping, Sequence

from recipe_website.schemas import (
    AvailableProduct,
    CatalogProduct,
    DraftIngredient,
    ShoppingItem,
)


def calculate_shopping_list(
    ingredients: Sequence[DraftIngredient],
    available: Mapping[str, AvailableProduct],
    catalog: Mapping[str, CatalogProduct],
) -> list[ShoppingItem]:
    requested: dict[str, float] = {}

    for ingredient in ingredients:
        requested[ingredient.product_id] = (
            requested.get(ingredient.product_id, 0.0) + ingredient.grams
        )

    shopping_list: list[ShoppingItem] = []

    for product_id, required_grams in requested.items():
        product = catalog.get(product_id)

        if product is None:
            raise ValueError(f"неизвестный продукт: {product_id}")

        if product.pantry:
            continue

        existing = available.get(product_id)

        if existing is None:
            available_grams = 0.0
        elif existing.grams is None:
            continue
        else:
            available_grams = existing.grams

        missing = required_grams - available_grams

        if missing > 1e-6:
            shopping_list.append(
                ShoppingItem(
                    product_id=product_id, name=product.name, missing_grams=missing
                )
            )

    return shopping_list
