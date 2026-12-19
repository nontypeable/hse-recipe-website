from pathlib import Path

import yaml
from pydantic import ValidationError

from recipe_website.schemas import CatalogProduct, ProductsFile


class ProductsDataError(ValueError):
    "Ошибка загрузки базы продуктов."


class ProductsLoader:
    FILES = (
        "products_core.yaml",
        "products_protein_veg.yaml",
        "products_other.yaml",
    )

    def __init__(self, data_dir: Path) -> None:
        self._data_dir = data_dir

    def _load_file(self, path: Path) -> list[CatalogProduct]:
        "Загрузка и валидация одного YAML-файла."
        try:
            with path.open(encoding="utf-8") as file:
                data = yaml.safe_load(file)

            return ProductsFile.model_validate(data).products

        except (OSError, UnicodeError, yaml.YAMLError, ValidationError) as exc:
            raise ProductsDataError(
                f"ошибка загрузки файла {path.name}: {exc}"
            ) from exc

    def load(self) -> dict[str, CatalogProduct]:
        "Объединение всех файлов в единую базу продуктов."
        products: dict[str, CatalogProduct] = {}

        for filename in self.FILES:
            path = self._data_dir / filename

            for product in self._load_file(path):
                if product.id in products:
                    raise ProductsDataError(
                        f"дубликат продукта {product.id} в файле {filename}"
                    )

                products[product.id] = product

        return products
