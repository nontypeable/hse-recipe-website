from collections.abc import Mapping, Sequence
from math import isfinite
from pathlib import Path
from types import MappingProxyType

from recipe_website.matching import match_product_id
from recipe_website.products_loader import ProductsLoader
from recipe_website.schemas import AvailableProduct, CatalogProduct

DEFAULT_DATA_DIR = Path(__file__).resolve().parent / "data"

DEFAULT_ALIASES: dict[str, str] = {
    "курица": "core_chicken_breast_raw",
    "куриная грудка": "core_chicken_breast_raw",
    "куриное филе": "core_chicken_breast_raw",
    "куриное бедро": "core_chicken_thigh_raw",
    "куриная голень": "core_chicken_drumstick_raw",
    "индейка": "core_turkey_breast_raw",
    "говядина": "core_beef_tenderloin",
    "свинина": "core_pork_tenderloin",
    "фарш": "core_ground_beef_90",
    "яйца": "core_chicken_egg_raw",
    "яйцо": "core_chicken_egg_raw",
    "яйцо куриное": "core_chicken_egg_raw",
    "рис": "core_white_rice_dry",
    "белый рис": "core_white_rice_dry",
    "бурый рис": "core_brown_rice_dry",
    "гречка": "core_buckwheat_dry",
    "гречневая крупа": "core_buckwheat_dry",
    "овсянка": "core_rolled_oats",
    "овсяные хлопья": "core_rolled_oats",
    "масло": "core_sunflower_oil",
    "подсолнечное масло": "core_sunflower_oil",
    "оливковое масло": "core_olive_oil",
    "треска": "core_cod",
    "минтай": "core_pollock",
    "лосось": "core_salmon_farmed",
    "тунец": "core_canned_tuna_water",
    "креветки": "core_shrimp",
    "кальмар": "core_squid",
}


def load_catalog(data_dir: Path | None = None) -> InMemoryProductCatalog:
    "Загрузка каталога продуктов из YAML-файлов."
    directory = DEFAULT_DATA_DIR if data_dir is None else data_dir
    return InMemoryProductCatalog(ProductsLoader(directory).load())


class InMemoryProductCatalog:
    "Каталог продуктов в оперативной памяти."

    def __init__(self, products: Mapping[str, CatalogProduct]) -> None:
        self._products = dict(products)
        self._by_name: dict[str, set[str]] = {}

        for product_id, product in self._products.items():
            for raw_name in (product.name, *product.aliases):
                normalized = self.normalize_name(raw_name)

                if normalized:
                    self._by_name.setdefault(normalized, set()).add(product_id)

        for alias, product_id in DEFAULT_ALIASES.items():
            if product_id not in self._products:
                continue
            normalized = self.normalize_name(alias)
            if normalized:
                self._by_name.setdefault(normalized, set()).add(product_id)

    @staticmethod
    def normalize_name(name: str) -> str:
        return " ".join(name.casefold().replace("ё", "е").split())

    @property
    def products(self) -> Mapping[str, CatalogProduct]:
        "Все продукты каталога по id."
        return MappingProxyType(self._products)

    @staticmethod
    def _to_available(
        product: CatalogProduct, grams: float | None = None
    ) -> AvailableProduct:
        return AvailableProduct(
            id=product.id,
            name=product.name,
            per_100g=product.per_100g,
            grams=grams,
            pantry=product.pantry,
            aliases=list(product.aliases),
        )

    def all_products(self) -> Sequence[AvailableProduct]:
        return [self._to_available(product) for product in self._products.values()]

    def resolve(self, name: str, grams: float) -> AvailableProduct | None:
        if not isfinite(grams) or grams <= 0:
            raise ValueError("масса продукта должна быть положительной")

        normalized = self.normalize_name(name)
        product_id = match_product_id(normalized, self._by_name)

        if product_id is None:
            return None

        return self._to_available(
            self._products[product_id],
            grams,
        )
