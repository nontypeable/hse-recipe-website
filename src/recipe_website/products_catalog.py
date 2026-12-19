from collections.abc import Mapping, Sequence
from math import isfinite
from pathlib import Path

from recipe_website.products_loader import ProductsLoader
from recipe_website.schemas import AvailableProduct, CatalogProduct

DEFAULT_DATA_DIR = Path(__file__).resolve().parent / "data"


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
            normalized = self.normalize_name(product.name)

            if normalized:
                self._by_name.setdefault(normalized, set()).add(product_id)

    @staticmethod
    def normalize_name(name: str) -> str:
        return " ".join(name.casefold().replace("ё", "е").split())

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
        )

    def all_products(self) -> Sequence[AvailableProduct]:
        return [self._to_available(product) for product in self._products.values()]

    def resolve(self, name: str, grams: float) -> AvailableProduct | None:
        if not isfinite(grams) or grams <= 0:
            raise ValueError("масса продукта должна быть положительной")

        normalized = self.normalize_name(name)
        product_ids = self._by_name.get(normalized, set())

        if len(product_ids) != 1:
            return None

        product_id = next(iter(product_ids))

        return self._to_available(
            self._products[product_id],
            grams,
        )
