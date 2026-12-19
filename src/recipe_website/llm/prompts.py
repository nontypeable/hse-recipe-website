from collections.abc import Sequence
from dataclasses import dataclass

from recipe_website.schemas import (
    MACRO_LABELS,
    AvailableProduct,
    DraftIngredient,
    Macro,
    Target,
)


@dataclass(frozen=True)
class Prompt:
    system: str
    user: str


def format_target(target: Target) -> str:
    lines: list[str] = []
    for key, value in target.specified().items():
        unit = "ккал" if key == "kcal" else "г"
        lines.append(f"- {MACRO_LABELS[key]}: {value:g} {unit}")
    return "\n".join(lines)


def format_totals(totals: Macro) -> str:
    return (
        f"калории {totals.kcal:.0f} ккал, белки {totals.protein:.1f} г, "
        f"жиры {totals.fat:.1f} г, углеводы {totals.carbs:.1f} г"
    )


def format_available(products: Sequence[AvailableProduct]) -> str:
    lines: list[str] = []
    for product in products:
        if product.pantry or product.grams is None:
            amount = "без ограничений"
        else:
            amount = f"{product.grams:g} г"
        lines.append(f"- {product.id} | {product.name} | {amount}")
    return "\n".join(lines)


def _format_ingredients(
    ingredients: Sequence[DraftIngredient],
    available: Sequence[AvailableProduct],
) -> str:
    names = {product.id: product.name for product in available}
    lines: list[str] = []
    for ingredient in ingredients:
        name = names.get(ingredient.product_id, "неизвестный продукт")
        lines.append(f"- {ingredient.product_id} ({name}): {ingredient.grams:g} г")
    return "\n".join(lines)


def build_parse_prompt(raw_text: str) -> Prompt:
    system = (
        "Ты - помощник, который разбирает список продуктов из свободного текста. "
        "Верни JSON по заданной схеме: поле products - список объектов с полями name и grams.\n"
        "Правила:\n"
        "- name - короткое название продукта на русском (например, «куриная грудка», «яйца», «рис»).\n"
        "- grams - количество в граммах числом.\n"
        "- Переводи штуки, ложки и стаканы в граммы: яйцо ≈ 55 г, луковица ≈ 100 г, "
        "зубчик чеснока ≈ 5 г, столовая ложка масла ≈ 15 г, стакан ≈ 200 г.\n"
        "- Если количество не указано, поставь разумный запас: 300–500 г для основных продуктов, "
        "1–2 шт для штучных.\n"
        "- Не добавляй продукты, которых нет в тексте.\n"
        "- Не пиши ничего, кроме JSON."
    )
    user = f"Список продуктов:\n{raw_text.strip()}"
    return Prompt(system=system, user=user)


def build_generate_prompt(
    *,
    available: Sequence[AvailableProduct],
    target: Target,
    count: int,
    tolerance_pct: float = 10.0,
) -> Prompt:
    system = (
        "Ты - повар-диетолог. Придумай простые домашние блюда на русском языке.\n"
        f"Нужно придумать {count} разных блюд. Для каждого блюда верни title, ingredients, "
        "steps и time_minutes.\n"
        "Правила:\n"
        "- Используй ТОЛЬКО продукты из списка доступных; в product_id указывай строго их id.\n"
        "- Продукты с пометкой «без ограничений» (соль, масло, специи и т.п.) можно брать в любом количестве.\n"
        "- Для остальных не превышай доступное количество граммов.\n"
        "- В ingredients указывай product_id и grams числом.\n"
        "- В steps - 2–5 коротких шагов приготовления.\n"
        "- time_minutes - реальное время приготовления в минутах.\n"
        "- Названия блюд должны различаться, и сами блюда не должны быть вариациями одного и того же.\n"
        "- Названия блюд должны быть осмысленными и обычными для русской кухни: без опечаток, "
        "выдуманных слов и странных сочетаний. Это должно быть название готового блюда, а не "
        "перечисление ингредиентов. Не копируй из списка доступных служебные описания вроде "
        "«сырая», «без кожи», «сухая». Если сложно — назови блюдо по основным ингредиентам "
        "(например, «Курица с гречкой»).\n"
        "- Название, ингредиенты и шаги приготовления должны относиться к одному и тому же блюду. "
        "В шагах упоминай только те продукты, которые есть в составе этого рецепта.\n"
        "- Включай в состав только продукты, которые действительно нужны этому блюду. "
        "Не добавляй продукты «для галочки» и в количестве меньше 1 г.\n"
        "- Соль, перец, сахар и другие приправы используй только если они есть в списке доступных "
        "и уместны для конкретного блюда.\n"
        "- Верни только JSON по схеме, без пояснений и markdown."
    )
    user = (
        f"Цель на одно блюдо (допуск ±{tolerance_pct:g}%):\n{format_target(target)}\n\n"
        f"Доступные продукты (id | название | количество):\n{format_available(available)}\n\n"
        f"Придумай {count} блюд."
    )
    return Prompt(system=system, user=user)


def build_title_prompt(
    ingredients: Sequence[str],
    steps: Sequence[str],
) -> Prompt:
    system = (
        "Ты - повар. Придумай одно короткое нормальное название блюда на русском языке "
        "по составу и шагам приготовления.\n"
        "Правила:\n"
        "- Название должно соответствовать и ингредиентам, и шагам приготовления.\n"
        "- Не перечисляй ингредиенты через «и» и запятые, а назови готовое блюдо "
        "(например, «Куриная грудка с картофелем», «Молочный коктейль с бананом»).\n"
        "- Не используй служебные описания вроде «сырая», «без кожи», «сухая», «варёная» "
        "и странные сочетания слов.\n"
        "- Верни JSON по схеме: поле title.\n"
        "- Не пиши ничего, кроме JSON."
    )
    steps_text = "; ".join(steps)
    user = (
        "Ингредиенты: "
        + ", ".join(ingredients)
        + f".\nШаги приготовления: {steps_text}."
    )
    return Prompt(system=system, user=user)


def build_correction_prompt(
    *,
    title: str,
    ingredients: Sequence[DraftIngredient],
    available: Sequence[AvailableProduct],
    target: Target,
    totals: Macro,
    issues: Sequence[str],
    tolerance_pct: float = 10.0,
) -> Prompt:
    system = (
        "Ты - повар-диетолог. Исправь состав и граммовки ингредиентов блюда, "
        "чтобы оно попало в цель по КБЖУ и не превысило доступные продукты.\n"
        "Правила:\n"
        "- Меняй только состав и граммовки; название и шаги приготовления останутся прежними.\n"
        "- Ингредиенты должны соответствовать названию и шагам приготовления блюда.\n"
        "- Используй только продукты из списка доступных, в product_id указывай строго их id.\n"
        "- Не превышай доступное количество для продуктов с ограничением.\n"
        "- Продукты с пометкой «без ограничений» можно использовать в любом количестве.\n"
        "- Включай только реально нужные ингредиенты, без продуктов «для галочки» и количеств меньше 1 г.\n"
        "- Не добавляй соль, перец, сахар и приправы, если они не нужны блюду или их нет в списке доступных.\n"
        "- Верни JSON по схеме: поле ingredients - итоговый список ингредиентов с product_id и grams.\n"
        "- Не пиши ничего, кроме JSON."
    )
    issues_text = "\n".join(f"- {issue}" for issue in issues)
    user = (
        f"Блюдо: «{title}»\n\n"
        f"Текущие ингредиенты:\n{_format_ingredients(ingredients, available)}\n\n"
        f"Сейчас (посчитано Python): {format_totals(totals)}\n\n"
        f"Цель на одно блюдо (допуск ±{tolerance_pct:g}%):\n{format_target(target)}\n\n"
        f"Проблемы:\n{issues_text}\n\n"
        f"Доступные продукты (id | название | количество):\n{format_available(available)}\n\n"
        "Верни исправленный список ингредиентов."
    )
    return Prompt(system=system, user=user)
