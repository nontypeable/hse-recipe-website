import pytest

from recipe_website.products_catalog import InMemoryProductCatalog
from recipe_website.schemas import CatalogMacro, CatalogProduct


@pytest.fixture
def product() -> CatalogProduct:
    return CatalogProduct(
        id="buckwheat",
        name="Гречневая крупа",
        per_100g=CatalogMacro(
            kcal=300,
            protein=12,
            fat=3,
            carbs=60,
            fiber=10,
        ),
    )


@pytest.fixture
def catalog(product: CatalogProduct) -> InMemoryProductCatalog:
    return InMemoryProductCatalog({product.id: product})


@pytest.mark.parametrize(
    "name",
    ["Гречневая крупа", "гречневая крупа", "ГРЕЧНЕВАЯ КРУПА", "  гречневая  крупа  "],
)
def test_resolve(
    catalog: InMemoryProductCatalog,
    product: CatalogProduct,
    name: str,
) -> None:
    result = catalog.resolve(name, 150)

    assert result is not None
    assert result.id == product.id
    assert result.name == product.name
    assert result.grams == 150
    assert result.per_100g.model_dump() == product.per_100g.model_dump()
    assert result.pantry is product.pantry


def test_all_products(catalog: InMemoryProductCatalog) -> None:
    products = catalog.all_products()

    assert len(products) == 1
    assert products[0].id == "buckwheat"
    assert products[0].grams is None


@pytest.mark.parametrize("name", ["неизвестный продукт", ""])
def test_unknown_product(catalog: InMemoryProductCatalog, name: str) -> None:
    assert catalog.resolve(name, 100) is None


@pytest.mark.parametrize(
    "grams",
    [0, -1, float("nan"), float("inf"), float("-inf")],
)
def test_invalid_grams(catalog: InMemoryProductCatalog, grams: float) -> None:
    with pytest.raises(ValueError):
        catalog.resolve("Гречневая крупа", grams)
