"""Тесты валидации данных каталога продуктов."""

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from recipe_website.products_loader import ProductsDataError, ProductsLoader
from recipe_website.schemas import CatalogMacro, CatalogProduct


@pytest.fixture
def macros_data() -> dict[str, float]:
    "Корректные тестовые данные пищевой ценности."
    return {
        "kcal": 90,
        "protein": 2,
        "fat": 0.5,
        "carbs": 18,
        "fiber": 3,
    }


@pytest.fixture
def product_data(macros_data: dict[str, float]) -> dict[str, object]:
    "Корректная запись каталога."
    return {
        "id": "test_product",
        "name": "Тестовый продукт",
        "per_100g": macros_data,
        "grams_per_unit": {"piece": 100.0},
        "pantry": False,
    }


def test_valid_product(product_data: dict[str, object]) -> None:
    "Проверка корректности значений продукта."

    product = CatalogProduct.model_validate(product_data)

    assert product.id == "test_product"
    assert product.name == "Тестовый продукт"

    assert product.per_100g.kcal == 90
    assert product.per_100g.protein == 2
    assert product.per_100g.fat == 0.5
    assert product.per_100g.carbs == 18
    assert product.per_100g.fiber == 3

    assert product.grams_per_unit == {"piece": 100.0}
    assert product.pantry is False


@pytest.mark.parametrize(
    "field",
    ["kcal", "protein", "fat", "carbs", "fiber"],
)
@pytest.mark.parametrize(
    "value",
    [-1.0, float("nan"), float("inf"), float("-inf")],
    ids=["negative", "nan", "positive_inf", "negative_inf"],
)
def test_invalid_macros(
    macros_data: dict[str, float], field: str, value: float
) -> None:
    "Проверка некорректных нутриентов."
    macros_data[field] = value

    with pytest.raises(ValidationError):
        CatalogMacro.model_validate(macros_data)


@pytest.mark.parametrize(
    "field",
    ["kcal", "protein", "fat", "carbs", "fiber"],
)
def test_missing_macro(macros_data: dict[str, float], field: str) -> None:
    "Проверка наличия обязательных полей нутриентов."
    del macros_data[field]

    with pytest.raises(ValidationError):
        CatalogMacro.model_validate(macros_data)


@pytest.mark.parametrize(
    "field",
    ["id", "name", "per_100g"],
)
def test_missing_product_field(product_data: dict[str, object], field: str) -> None:
    "Проверка наличия обязательных полей продукта."
    del product_data[field]

    with pytest.raises(ValidationError):
        CatalogProduct.model_validate(product_data)


@pytest.mark.parametrize(
    "units",
    [
        {"unknown": 10.0},
        {"piece": -10.0},
        {"piece": 0.0},
        {"table spoon": float("nan")},
        {"tee spoon": float("inf")},
    ],
    ids=[
        "unknown_unit",
        "negative_weight",
        "zero_weight",
        "nan_weight",
        "infinite_weight",
    ],
)
def test_invalid_units(
    product_data: dict[str, object], units: dict[str, float]
) -> None:
    "Некорректные значения единиц измерения не конвертируются."
    product_data["grams_per_unit"] = units

    with pytest.raises(ValidationError):
        CatalogProduct.model_validate(product_data)


@pytest.fixture
def yaml_database(tmp_path: Path, product_data: dict[str, object]) -> Path:
    "Создание трёх временных YAML-файлов."

    filenames = (
        "products_core.yaml",
        "products_protein_veg.yaml",
        "products_other.yaml",
    )

    for index, filename in enumerate(filenames):
        data = {**product_data, "id": f"product_{index}"}

        with (tmp_path / filename).open("w", encoding="utf-8") as file:
            yaml.safe_dump({"products": [data]}, file, allow_unicode=True)

    return tmp_path


def test_repository_data_loads() -> None:
    "Проверка загрузки реальной базы продуктов из репозитория."
    data_dir = Path(__file__).resolve().parents[2] / "src" / "recipe_website" / "data"

    products = ProductsLoader(data_dir).load()

    assert len(products) == 131
    assert "core_buckwheat_dry" in products
    assert "veg_tomato" in products
    assert "other_salt" in products


def test_load_products(yaml_database: Path) -> None:
    "Проверка объединения трёх YAML-файлов."

    loader = ProductsLoader(yaml_database)
    products = loader.load()

    assert len(products) == 3

    assert set(products.keys()) == {
        "product_0",
        "product_1",
        "product_2",
    }

    for product_id, product in products.items():
        assert product.id == product_id
        assert product.name == "Тестовый продукт"
        assert product.per_100g.kcal == 90
        assert product.per_100g.protein == 2
        assert product.per_100g.fat == 0.5
        assert product.per_100g.carbs == 18
        assert product.per_100g.fiber == 3
        assert product.grams_per_unit == {"piece": 100.0}
        assert product.pantry is False


def test_duplicate_product_id(
    yaml_database: Path, product_data: dict[str, object]
) -> None:
    "Проверка обнаружения дублей между файлами."

    product_data["id"] = "product_0"

    path = yaml_database / "products_other.yaml"

    with path.open("w", encoding="utf-8") as file:
        yaml.safe_dump({"products": [product_data]}, file)

    loader = ProductsLoader(yaml_database)

    with pytest.raises(ProductsDataError, match="дубликат продукта product_0"):
        loader.load()


@pytest.mark.parametrize(
    "filename",
    [
        "products_core.yaml",
        "products_protein_veg.yaml",
        "products_other.yaml",
    ],
)
def test_missing_file(yaml_database: Path, filename: str) -> None:
    "Проверка загрузчика при отсутствии файла."

    (yaml_database / filename).unlink()

    loader = ProductsLoader(yaml_database)

    with pytest.raises(ProductsDataError, match=filename):
        loader.load()


@pytest.mark.parametrize(
    "content",
    [
        "products: [",
        "products: 123",
        "products:\n  - id: invalid",
        "",
    ],
    ids=[
        "invalid_yaml",
        "invalid_structure",
        "missing_product_fields",
        "empty_file",
    ],
)
def test_invalid_yaml(yaml_database: Path, content: str) -> None:
    "Проверка обработки некорректного YAML."

    path = yaml_database / "products_core.yaml"
    path.write_text(content, encoding="utf-8")

    loader = ProductsLoader(yaml_database)

    with pytest.raises(ProductsDataError, match="products_core.yaml"):
        loader.load()
