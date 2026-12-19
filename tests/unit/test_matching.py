import pytest

from recipe_website.matching import match_product_id


@pytest.fixture
def names() -> dict[str, set[str]]:
    return {
        "гречневая крупа": {"buckwheat"},
        "куриная грудка": {"chicken"},
        "оливковое масло": {"olive_oil"},
    }


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("гречневая крупа", "buckwheat"),
        ("гречнева крупа", "buckwheat"),
        ("крупа гречневая", "buckwheat"),
        ("куриная грутка", "chicken"),
        ("оливкавое масло", "olive_oil"),
        ("неизвестный продукт", None),
        ("", None),
    ],
)
def test_matching(
    names: dict[str, set[str]],
    query: str,
    expected: str | None,
) -> None:
    assert match_product_id(query, names) == expected


def test_ambiguous_match() -> None:
    names = {
        "рис белый": {"rice_1", "rice_2"},
    }

    assert match_product_id("рис белый", names) is None


def test_empty_catalog() -> None:
    assert match_product_id("рис", {}) is None
