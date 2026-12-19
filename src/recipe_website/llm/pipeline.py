import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from recipe_website.llm.client import LLMClient, LLMError
from recipe_website.llm.prompts import (
    build_correction_prompt,
    build_generate_prompt,
    build_parse_prompt,
    build_title_prompt,
)
from recipe_website.schemas import (
    MACRO_LABELS,
    AvailableProduct,
    DraftIngredient,
    GenerationResult,
    Macro,
    NutritionEvaluator,
    ParsedProduct,
    ParsedProducts,
    ProductCatalog,
    Recipe,
    RecipeCorrection,
    RecipeDraft,
    RecipeDrafts,
    RecipeIngredient,
    RecipeTitle,
    Target,
    TargetCheck,
)

PARSE_MAX_TOKENS = 512
GENERATE_MAX_TOKENS = 4096
CORRECTION_MAX_TOKENS = 1024
DRAFTS_COUNT = 4

_MACRO_UNITS: dict[str, str] = {
    "kcal": "ккал",
    "protein": "г",
    "fat": "г",
    "carbs": "г",
}

_WORD_RE = re.compile(r"[а-яёa-z]+", re.IGNORECASE)

# Слова, которые допустимы в названии блюда помимо названий ингредиентов.
_TITLE_WORDS: frozenset[str] = frozenset(
    {
        "блюдо",
        "блюда",
        "быстрый",
        "быстрая",
        "быстрое",
        "ванильный",
        "ванильная",
        "варёный",
        "варёная",
        "варёное",
        "варёные",
        "вкусный",
        "вкусная",
        "вкусное",
        "гарнир",
        "гарнира",
        "горячий",
        "горячая",
        "горячее",
        "десерт",
        "десерта",
        "домашний",
        "домашняя",
        "домашнее",
        "жареный",
        "жареная",
        "жареное",
        "жареные",
        "завтрак",
        "завтрака",
        "запеканка",
        "запеканки",
        "запечённый",
        "запечённая",
        "запечённое",
        "запечённые",
        "зелень",
        "зелени",
        "каша",
        "каши",
        "коктейль",
        "коктейля",
        "котлета",
        "котлеты",
        "крем",
        "крема",
        "кремовый",
        "кремовая",
        "кремовое",
        "куриный",
        "куриная",
        "куриное",
        "лёгкий",
        "лёгкая",
        "лёгкое",
        "молочный",
        "молочная",
        "молочное",
        "мясной",
        "мясная",
        "мясное",
        "напиток",
        "напитка",
        "нежный",
        "нежная",
        "нежное",
        "обед",
        "обеда",
        "овощной",
        "овощная",
        "овощное",
        "овощи",
        "овощей",
        "овощами",
        "омлет",
        "омлета",
        "основное",
        "пюре",
        "рагу",
        "рис",
        "рисовая",
        "рисовое",
        "рисовый",
        "салат",
        "салата",
        "свежий",
        "свежая",
        "свежее",
        "свежие",
        "сливочный",
        "сливочная",
        "сливочное",
        "смузи",
        "сочный",
        "сочная",
        "сочное",
        "суп",
        "супа",
        "сытный",
        "сытная",
        "сытное",
        "томат",
        "томаты",
        "томатами",
        "тушёный",
        "тушёная",
        "тушёное",
        "ужин",
        "ужина",
        "фруктовый",
        "фруктовая",
        "фруктовое",
        "фрукты",
        "фруктов",
        "холодный",
        "холодная",
        "холодное",
        "шоколадный",
        "шоколадная",
        "шоколадное",
        "ягодный",
        "ягодная",
        "ягодное",
        "ягоды",
        "ягод",
        "бедро",
        "бедра",
        "бедром",
        "филе",
        "грудка",
        "грудки",
        "грудкой",
        "голень",
        "голени",
        "курица",
        "курицу",
        "курицей",
        "курицы",
        "куриные",
        "картофель",
        "картофеля",
        "картофелем",
        "картофелю",
        "картошка",
        "картошки",
        "картошкой",
        "картошку",
        "мясо",
        "мяса",
        "мясом",
        "рыба",
        "рыбы",
        "рыбой",
        "рыбный",
        "рыбная",
        "рыбное",
        "овсянка",
        "овсянки",
        "творог",
        "творожный",
        "творожная",
        "творожное",
        "сырный",
        "сырная",
        "сырное",
        "сливки",
        "сливок",
        "сливками",
        "соус",
        "соуса",
        "соусом",
        "паста",
        "пасты",
        "пастой",
        "пудинг",
        "пудинга",
        "пирог",
        "пирога",
        "пирожок",
        "пирожки",
        "блин",
        "блины",
        "блинчики",
        "оладьи",
        "печенье",
        "печенья",
        "кекс",
        "кексы",
        "маффин",
        "маффины",
        "тост",
        "тосты",
        "бутерброд",
        "бутерброды",
        "сэндвич",
        "сэндвичи",
        "плов",
        "плова",
        "ризотто",
        "паэлья",
        "лазанья",
        "вареники",
        "пельмени",
        "манты",
        "хинкали",
        "шашлык",
        "жаркое",
        "гуляш",
        "бефстроганов",
        "борщ",
        "щи",
        "уха",
        "солянка",
        "окрошка",
        "рассольник",
        "бульон",
        "бульона",
        "закуска",
        "закуски",
        "намазка",
        "паштет",
        "хумус",
        "йогурт",
        "йогурта",
        "творожок",
        "сырники",
        "гратен",
        "чили",
        "карри",
        "густой",
        "густая",
        "густое",
        "воздушный",
        "воздушная",
        "воздушное",
        "пышный",
        "пышная",
        "пышное",
        "хрустящий",
        "хрустящая",
        "хрустящее",
        "отварной",
        "отварная",
        "отварное",
        "сладкий",
        "сладкая",
        "сладкое",
        "острый",
        "острая",
        "острое",
        "пряный",
        "пряная",
        "пряное",
        "копчёный",
        "копчёная",
        "копчёное",
        "солёный",
        "солёная",
        "солёное",
        "постный",
        "постная",
        "постное",
        "диетический",
        "диетическая",
        "диетическое",
        "вегетарианский",
        "вегетарианская",
        "вегетарианское",
        "гречневый",
        "гречневая",
        "гречневое",
        "овсяный",
        "овсяная",
        "овсяное",
        "яблочный",
        "яблочная",
        "яблочное",
        "банановый",
        "банановая",
        "банановое",
        "медовый",
        "медовая",
        "медовое",
        "ореховый",
        "ореховая",
        "ореховое",
        "в",
        "во",
        "и",
        "или",
        "к",
        "ко",
        "на",
        "над",
        "о",
        "об",
        "от",
        "по",
        "под",
        "при",
        "про",
        "с",
        "со",
        "у",
        "без",
        "для",
        "до",
        "из",
        "за",
        "как",
        "что",
        "это",
    }
)

_TITLE_BANNED_WORDS: frozenset[str] = frozenset(
    {
        "сырая",
        "сырой",
        "сырое",
        "сырые",
        "кожи",
        "кожей",
        "видимого",
        "жира",
        "сухая",
        "сухой",
        "сухое",
        "сухие",
        "сухим",
        "фермерский",
        "фермерская",
        "фермерское",
        "атлантический",
        "атлантическая",
        "атлантическое",
        "длиннозёрный",
        "длиннозёрная",
        "длиннозёрное",
        "отжима",
        "холодного",
    }
)


class PipelineError(RuntimeError):
    pass


@dataclass(frozen=True)
class _Evaluation:
    ingredients: list[RecipeIngredient]
    totals: Macro
    check: TargetCheck
    issues: list[str]
    products_ok: bool

    @property
    def is_ok(self) -> bool:
        return self.products_ok and self.check.in_target


class RecipePipeline:
    def __init__(
        self,
        *,
        llm: LLMClient,
        catalog: ProductCatalog,
        nutrition: NutritionEvaluator,
        tolerance_pct: float = 10.0,
        max_corrections: int = 2,
    ) -> None:
        if tolerance_pct <= 0:
            raise ValueError("tolerance_pct должен быть положительным")
        if max_corrections < 0:
            raise ValueError("max_corrections не может быть отрицательным")
        self._llm = llm
        self._catalog = catalog
        self._nutrition = nutrition
        self._tolerance_pct = tolerance_pct
        self._max_corrections = max_corrections

    async def generate(
        self,
        raw_products: str,
        target: Target,
        *,
        max_recipes: int = 5,
    ) -> GenerationResult:
        if not raw_products.strip():
            raise PipelineError("Список продуктов пуст")
        if max_recipes < 1:
            raise PipelineError("max_recipes должно быть не меньше 1")

        warnings: list[str] = []
        parsed = await self._parse_products(raw_products)
        resolved, resolve_warnings = self._resolve_products(parsed.products)
        warnings.extend(resolve_warnings)
        if not resolved:
            warnings.append("Не удалось распознать ни один продукт из списка")
            return GenerationResult(recipes=[], warnings=warnings)

        available = resolved
        draft_count = min(max(DRAFTS_COUNT, max_recipes + 1), 10)
        drafts = await self._generate_drafts(available, target, count=draft_count)
        available_by_id = {product.id: product for product in available}

        candidates: list[Recipe] = []
        for draft in drafts.recipes:
            recipe = await self._correct_and_evaluate(
                draft, available, available_by_id, target
            )
            if recipe is not None:
                candidates.append(recipe)

        exact = [recipe for recipe in candidates if recipe.in_target]
        if exact:
            selected = self._select_recipes(exact, max_recipes)
        else:
            selected = self._select_recipes(candidates, max_recipes)
            if selected:
                warnings.append(
                    "Точных попаданий в цель нет — показаны ближайшие варианты"
                )
        if not selected:
            warnings.append(
                "Не удалось подобрать блюда — попробуйте изменить продукты или цель"
            )
        return GenerationResult(
            recipes=selected,
            warnings=warnings,
            available=available,
        )

    async def _parse_products(self, raw_products: str) -> ParsedProducts:
        prompt = build_parse_prompt(raw_products)
        return await self._llm.complete(
            system=prompt.system,
            user=prompt.user,
            response_model=ParsedProducts,
            num_predict=PARSE_MAX_TOKENS,
        )

    def _resolve_products(
        self,
        parsed_products: Sequence[ParsedProduct],
    ) -> tuple[list[AvailableProduct], list[str]]:
        resolved: dict[str, AvailableProduct] = {}
        warnings: list[str] = []
        for item in parsed_products:
            product = self._catalog.resolve(item.name, item.grams)
            if product is None:
                warnings.append(
                    f"Не удалось распознать продукт «{item.name}» — пропускаю"
                )
                continue
            existing = resolved.get(product.id)
            if (
                existing is not None
                and not product.pantry
                and existing.grams is not None
                and product.grams is not None
            ):
                resolved[product.id] = existing.model_copy(
                    update={"grams": existing.grams + product.grams}
                )
            elif existing is None:
                resolved[product.id] = product
        return list(resolved.values()), warnings

    async def _generate_drafts(
        self,
        available: Sequence[AvailableProduct],
        target: Target,
        *,
        count: int,
    ) -> RecipeDrafts:
        prompt = build_generate_prompt(
            available=available,
            target=target,
            count=count,
            tolerance_pct=self._tolerance_pct,
        )
        return await self._llm.complete(
            system=prompt.system,
            user=prompt.user,
            response_model=RecipeDrafts,
            num_predict=GENERATE_MAX_TOKENS,
        )

    async def _correct_and_evaluate(
        self,
        draft: RecipeDraft,
        available: Sequence[AvailableProduct],
        available_by_id: Mapping[str, AvailableProduct],
        target: Target,
    ) -> Recipe | None:
        current = draft
        evaluation = self._evaluate(current.ingredients, available_by_id, target)
        current, evaluation = self._try_scaling(
            current, evaluation, available_by_id, target
        )
        rounds = 0
        while not evaluation.is_ok and rounds < self._max_corrections:
            prompt = build_correction_prompt(
                title=current.title,
                ingredients=current.ingredients,
                available=available,
                target=target,
                totals=evaluation.totals,
                issues=evaluation.issues,
                tolerance_pct=self._tolerance_pct,
            )
            correction = await self._llm.complete(
                system=prompt.system,
                user=prompt.user,
                response_model=RecipeCorrection,
                num_predict=CORRECTION_MAX_TOKENS,
            )
            current = current.model_copy(update={"ingredients": correction.ingredients})
            evaluation = self._evaluate(current.ingredients, available_by_id, target)
            current, evaluation = self._try_scaling(
                current, evaluation, available_by_id, target
            )
            rounds += 1
        if not evaluation.products_ok:
            return None
        title = await self._ensure_sane_title(
            current.title,
            current.steps,
            evaluation.ingredients,
            available_by_id,
        )
        if not self._recipe_is_consistent(
            title,
            current.steps,
            evaluation.ingredients,
            available_by_id,
        ):
            return None
        return Recipe(
            title=title,
            ingredients=evaluation.ingredients,
            steps=current.steps,
            time_minutes=current.time_minutes,
            totals=evaluation.totals,
            in_target=evaluation.check.in_target,
            deviation=evaluation.check.deviation,
        )

    def _try_scaling(
        self,
        draft: RecipeDraft,
        evaluation: _Evaluation,
        available_by_id: Mapping[str, AvailableProduct],
        target: Target,
    ) -> tuple[RecipeDraft, _Evaluation]:
        candidate = self._scale_to_target(
            draft.ingredients,
            available_by_id,
            target,
            evaluation,
        )
        if candidate is None:
            return draft, evaluation
        scaled_ingredients, scaled_evaluation = candidate
        scaled_draft = draft.model_copy(update={"ingredients": scaled_ingredients})
        return scaled_draft, scaled_evaluation

    def _scale_to_target(
        self,
        ingredients: Sequence[DraftIngredient],
        available_by_id: Mapping[str, AvailableProduct],
        target: Target,
        evaluation: _Evaluation,
    ) -> tuple[list[DraftIngredient], _Evaluation] | None:
        requested: dict[str, float] = {}
        for ingredient in ingredients:
            if ingredient.product_id not in available_by_id:
                return None
            requested[ingredient.product_id] = (
                requested.get(ingredient.product_id, 0.0) + ingredient.grams
            )

        actual = {
            "kcal": evaluation.totals.kcal,
            "protein": evaluation.totals.protein,
            "fat": evaluation.totals.fat,
            "carbs": evaluation.totals.carbs,
        }
        factors = [
            goal / actual[key]
            for key, goal in target.specified().items()
            if actual[key] > 0
        ]
        if not factors:
            return None

        max_factor: float | None = None
        for product_id, grams in requested.items():
            product = available_by_id[product_id]
            if not product.pantry and product.grams is not None:
                limit = product.grams / grams
                max_factor = limit if max_factor is None else min(max_factor, limit)

        best_ingredients: list[DraftIngredient] | None = None
        best_evaluation: _Evaluation | None = None
        best_rank = self._evaluation_rank(evaluation)
        for factor in factors:
            capped = min(factor, max_factor) if max_factor is not None else factor
            if capped <= 0 or abs(capped - 1.0) < 1e-9:
                continue
            scaled = [
                DraftIngredient(
                    product_id=ingredient.product_id,
                    grams=max(round(ingredient.grams * capped, 1), 0.1),
                )
                for ingredient in ingredients
            ]
            scaled_evaluation = self._evaluate(scaled, available_by_id, target)
            rank = self._evaluation_rank(scaled_evaluation)
            if rank < best_rank:
                best_ingredients = scaled
                best_evaluation = scaled_evaluation
                best_rank = rank
        if best_ingredients is None or best_evaluation is None:
            return None
        return best_ingredients, best_evaluation

    def _evaluation_rank(self, evaluation: _Evaluation) -> tuple[int, float]:
        products_rank = 0 if evaluation.products_ok else 1
        return products_rank, sum(
            abs(value) for value in evaluation.check.deviation.values()
        )

    def _evaluate(
        self,
        ingredients: Sequence[DraftIngredient],
        available_by_id: Mapping[str, AvailableProduct],
        target: Target,
    ) -> _Evaluation:
        requested: dict[str, float] = {}
        order: list[str] = []
        for ingredient in ingredients:
            if ingredient.product_id not in requested:
                requested[ingredient.product_id] = 0.0
                order.append(ingredient.product_id)
            requested[ingredient.product_id] += ingredient.grams

        rows: list[RecipeIngredient] = []
        issues: list[str] = []
        products_ok = True
        totals = Macro()
        for product_id in order:
            grams = requested[product_id]
            product = available_by_id.get(product_id)
            if product is None:
                products_ok = False
                issues.append(
                    f"Продукт с id «{product_id}» отсутствует в списке доступных — "
                    "используй только id из списка"
                )
                continue
            if (
                not product.pantry
                and product.grams is not None
                and grams > product.grams + 1e-6
            ):
                products_ok = False
                issues.append(
                    f"Продукта «{product.name}» ({product_id}) нужно {grams:g} г, "
                    f"а есть только {product.grams:g} г"
                )
            macros = self._nutrition.macros_for(product, grams)
            rows.append(
                RecipeIngredient(
                    product_id=product.id,
                    name=product.name,
                    grams=grams,
                    macros=macros,
                )
            )
            totals = Macro(
                kcal=totals.kcal + macros.kcal,
                protein=totals.protein + macros.protein,
                fat=totals.fat + macros.fat,
                carbs=totals.carbs + macros.carbs,
            )
        check = self._nutrition.check_target(totals, target, self._tolerance_pct)
        if not check.in_target:
            issues.extend(self._describe_target_issues(totals, target, check))
        return _Evaluation(
            ingredients=rows,
            totals=totals,
            check=check,
            issues=issues,
            products_ok=products_ok,
        )

    def _describe_target_issues(
        self,
        totals: Macro,
        target: Target,
        check: TargetCheck,
    ) -> list[str]:
        actual = {
            "kcal": totals.kcal,
            "protein": totals.protein,
            "fat": totals.fat,
            "carbs": totals.carbs,
        }
        issues: list[str] = []
        for key, goal in target.specified().items():
            deviation = check.deviation.get(key, 0.0)
            if abs(deviation) > self._tolerance_pct:
                issues.append(
                    f"{MACRO_LABELS[key]}: сейчас {actual[key]:g} {_MACRO_UNITS[key]}, "
                    f"цель {goal:g} {_MACRO_UNITS[key]} ({deviation:+.0f}%)"
                )
        return issues

    def _title_is_sane(
        self,
        title: str,
        ingredients: Sequence[RecipeIngredient],
        available_by_id: Mapping[str, AvailableProduct],
    ) -> bool:
        words = [
            word.replace("ё", "е")
            for word in _WORD_RE.findall(title.casefold())
            if len(word) >= 3
        ]
        if not words:
            return False
        vocabulary: list[str] = []
        for ingredient in ingredients:
            product = available_by_id.get(ingredient.product_id)
            if product is None:
                continue
            for raw in (product.name, *product.aliases):
                vocabulary.extend(
                    word.replace("ё", "е")
                    for word in _WORD_RE.findall(raw.casefold())
                    if len(word) >= 3
                )
        title_words = {word.replace("ё", "е") for word in _TITLE_WORDS}
        banned_words = {word.replace("ё", "е") for word in _TITLE_BANNED_WORDS}
        if any(word in banned_words for word in words):
            return False
        for word in words:
            if word in title_words:
                continue
            if any(word[:3] == known[:3] for known in vocabulary):
                continue
            return False
        return True

    async def _ensure_sane_title(
        self,
        title: str,
        steps: Sequence[str],
        ingredients: Sequence[RecipeIngredient],
        available_by_id: Mapping[str, AvailableProduct],
    ) -> str:
        if self._title_is_sane(title, ingredients, available_by_id):
            return title
        names: list[str] = []
        for ingredient in ingredients:
            product = available_by_id.get(ingredient.product_id)
            if product is not None and product.name not in names:
                names.append(product.name)
        prompt = build_title_prompt(names, steps)
        try:
            response = await self._llm.complete(
                system=prompt.system,
                user=prompt.user,
                response_model=RecipeTitle,
                num_predict=64,
            )
        except LLMError:
            return self._fallback_title(ingredients, available_by_id)
        candidate = response.title.strip()
        if self._title_is_sane(candidate, ingredients, available_by_id):
            return candidate
        return self._fallback_title(ingredients, available_by_id)

    def _clean_product_name(self, name: str) -> str:
        skip = {word.replace("ё", "е") for word in _TITLE_BANNED_WORDS} | {
            "без",
            "кожи",
            "кожей",
            "с",
            "видимого",
            "жира",
        }
        parts: list[str] = []
        for raw in name.split():
            word = raw.strip(",()")
            if not word or any(char.isdigit() for char in word):
                continue
            if word.casefold().replace("ё", "е") in skip:
                continue
            parts.append(word)
        return " ".join(parts).strip()

    def _instrumental(self, phrase: str) -> str:
        words = phrase.split()
        if not words:
            return phrase
        last = words[-1]
        lower = last.casefold()
        if lower.endswith(("а", "я")):
            ending = "ой" if lower.endswith("а") else "ей"
            words[-1] = last[:-1] + ending
        elif lower.endswith("ь"):
            feminine = {"морковь", "соль", "фасоль", "свекровь"}
            words[-1] = last[:-1] + ("ью" if lower in feminine else "ем")
        elif lower.endswith("о"):
            words[-1] = last[:-1] + "ом"
        elif lower.endswith("й"):
            words[-1] = last[:-1] + "ем"
        elif lower.endswith(("ы", "и")):
            words[-1] = last[:-1] + "ами"
        elif lower.endswith("е"):
            words[-1] = last
        else:
            words[-1] = last + "ом"
        return " ".join(words)

    def _fallback_title(
        self,
        ingredients: Sequence[RecipeIngredient],
        available_by_id: Mapping[str, AvailableProduct],
    ) -> str:
        names: list[str] = []
        for ingredient in ingredients:
            product = available_by_id.get(ingredient.product_id)
            if product is None or product.pantry:
                continue
            cleaned = self._clean_product_name(product.name)
            if cleaned and cleaned not in names:
                names.append(cleaned)
        if not names:
            for ingredient in ingredients:
                product = available_by_id.get(ingredient.product_id)
                if product is None:
                    continue
                cleaned = self._clean_product_name(product.name)
                if cleaned and cleaned not in names:
                    names.append(cleaned)
        if not names:
            return "Рецепт"
        main = names[0][:1].upper() + names[0][1:]
        if len(names) == 1:
            return main
        second = names[1].lower()
        return f"{main} с {self._instrumental(second)}"

    def _mentioned_product_ids(
        self,
        text: str,
        available_by_id: Mapping[str, AvailableProduct],
    ) -> set[str]:
        words = [
            word.replace("ё", "е")
            for word in _WORD_RE.findall(text.casefold())
            if len(word) >= 3
        ]
        mentioned: set[str] = set()
        for product_id, product in available_by_id.items():
            vocabulary: list[str] = []
            for raw in (product.name, *product.aliases):
                vocabulary.extend(
                    word.replace("ё", "е")
                    for word in _WORD_RE.findall(raw.casefold())
                    if len(word) >= 3
                )
            if any(word[:3] == known[:3] for word in words for known in vocabulary):
                mentioned.add(product_id)
        return mentioned

    def _recipe_is_consistent(
        self,
        title: str,
        steps: Sequence[str],
        ingredients: Sequence[RecipeIngredient],
        available_by_id: Mapping[str, AvailableProduct],
    ) -> bool:
        ingredient_ids = {item.product_id for item in ingredients}
        title_mentions = self._mentioned_product_ids(title, available_by_id)
        steps_mentions = self._mentioned_product_ids(
            " ".join(steps),
            available_by_id,
        )
        if not title_mentions <= ingredient_ids:
            return False
        if not steps_mentions <= ingredient_ids:
            return False
        if title_mentions and steps_mentions:
            return bool(title_mentions & steps_mentions)
        return True

    def _select_recipes(
        self,
        recipes: Sequence[Recipe],
        max_recipes: int,
    ) -> list[Recipe]:
        selected: list[Recipe] = []
        seen_titles: set[str] = set()
        seen_compositions: set[tuple[tuple[str, float], ...]] = set()
        for recipe in sorted(recipes, key=self._deviation_score):
            title_key = " ".join(_WORD_RE.findall(recipe.title.casefold()))
            composition_key = tuple(
                sorted(
                    (item.product_id, round(item.grams, 1))
                    for item in recipe.ingredients
                )
            )
            if title_key in seen_titles or composition_key in seen_compositions:
                continue
            seen_titles.add(title_key)
            seen_compositions.add(composition_key)
            selected.append(recipe)
            if len(selected) >= max_recipes:
                break
        return selected

    def _deviation_score(self, recipe: Recipe) -> float:
        return sum(abs(value) for value in recipe.deviation.values())


async def generate_recipes(
    raw_products: str,
    target: Target,
    *,
    llm: LLMClient,
    catalog: ProductCatalog,
    nutrition: NutritionEvaluator,
    max_recipes: int = 5,
    tolerance_pct: float = 10.0,
    max_corrections: int = 2,
) -> GenerationResult:
    pipeline = RecipePipeline(
        llm=llm,
        catalog=catalog,
        nutrition=nutrition,
        tolerance_pct=tolerance_pct,
        max_corrections=max_corrections,
    )
    return await pipeline.generate(raw_products, target, max_recipes=max_recipes)
