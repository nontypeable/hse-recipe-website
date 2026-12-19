from math import isfinite
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, ValidationError

from recipe_website.config import settings
from recipe_website.llm.client import LLMError, OllamaClient
from recipe_website.llm.pipeline import PipelineError, RecipePipeline
from recipe_website.nutrition.calculator import nutrient_calculator
from recipe_website.products_catalog import InMemoryProductCatalog, load_catalog
from recipe_website.schemas import (
    MACRO_LABELS,
    DraftIngredient,
    GenerationResponse,
    GenerationResult,
    RecipeWithShopping,
    Target,
)
from recipe_website.shopping import calculate_shopping_list

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def format_grams(value: float) -> str:
    "Форматирование граммов без потери долей и лишнего .0."
    rounded = round(value, 1)
    if abs(rounded - round(rounded)) < 1e-9:
        return str(round(rounded))
    return f"{rounded:.1f}"


templates.env.filters["grams"] = format_grams


class GenerateRequest(BaseModel):
    "Запрос на генерацию рецептов."

    products: str = Field(
        min_length=1, description="Список продуктов свободным текстом"
    )
    target: Target
    max_recipes: int = Field(default=3, ge=1, le=10)


def _with_shopping(
    result: GenerationResult,
    catalog: InMemoryProductCatalog,
) -> GenerationResponse:
    available_by_id = {product.id: product for product in result.available}
    recipes: list[RecipeWithShopping] = []
    for recipe in result.recipes:
        ingredients = [
            DraftIngredient(product_id=item.product_id, grams=item.grams)
            for item in recipe.ingredients
        ]
        shopping = calculate_shopping_list(
            ingredients,
            available_by_id,
            catalog.products,
        )
        recipes.append(RecipeWithShopping(**recipe.model_dump(), shopping=shopping))
    return GenerationResponse(recipes=recipes, warnings=result.warnings)


async def _generate(
    pipeline: RecipePipeline,
    catalog: InMemoryProductCatalog,
    products: str,
    target: Target,
    max_recipes: int,
) -> GenerationResponse:
    try:
        result = await pipeline.generate(
            products,
            target,
            max_recipes=max_recipes,
        )
    except PipelineError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return _with_shopping(result, catalog)


def _parse_optional_number(value: str, label: str) -> float | None:
    text = value.strip().replace(",", ".")
    if not text:
        return None
    try:
        number = float(text)
    except ValueError as exc:
        raise ValueError(f"{label}: введите число") from exc
    if not isfinite(number) or number <= 0:
        raise ValueError(f"{label}: значение должно быть положительным")
    return number


def _parse_max_recipes(value: str) -> int:
    text = value.strip()
    try:
        amount = int(text)
    except ValueError as exc:
        raise ValueError("Количество рецептов: введите целое число от 1 до 10") from exc
    if not 1 <= amount <= 10:
        raise ValueError("Количество рецептов: введите целое число от 1 до 10")
    return amount


def create_app(
    *,
    pipeline: RecipePipeline | None = None,
    catalog: InMemoryProductCatalog | None = None,
) -> FastAPI:
    loaded_catalog = catalog if catalog is not None else load_catalog()
    active_pipeline = pipeline
    if active_pipeline is None:
        active_pipeline = RecipePipeline(
            llm=OllamaClient(model=settings.ollama_model, host=settings.ollama_url),
            catalog=loaded_catalog,
            nutrition=nutrient_calculator(),
        )

    fastapi_app = FastAPI(title="HSE Recipe Website", version="0.2.0")
    fastapi_app.state.pipeline = active_pipeline
    fastapi_app.state.catalog = loaded_catalog

    @fastapi_app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @fastapi_app.get("/", response_class=HTMLResponse)
    async def index(request: Request) -> HTMLResponse:
        context = {
            "request": request,
            "result": None,
            "error": None,
            "form": {
                "products": "",
                "kcal": "",
                "protein": "",
                "fat": "",
                "carbs": "",
                "max_recipes": "3",
            },
            "macro_labels": MACRO_LABELS,
        }
        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context=context,
        )

    @fastapi_app.post("/recipes", response_class=HTMLResponse)
    async def generate_form(
        request: Request,
        products: Annotated[str, Form()] = "",
        kcal: Annotated[str, Form()] = "",
        protein: Annotated[str, Form()] = "",
        fat: Annotated[str, Form()] = "",
        carbs: Annotated[str, Form()] = "",
        max_recipes: Annotated[str, Form()] = "3",
    ) -> HTMLResponse:
        form = {
            "products": products,
            "kcal": kcal,
            "protein": protein,
            "fat": fat,
            "carbs": carbs,
            "max_recipes": max_recipes,
        }
        context: dict[str, object] = {
            "request": request,
            "result": None,
            "error": None,
            "form": form,
            "macro_labels": MACRO_LABELS,
        }
        try:
            target = Target(
                kcal=_parse_optional_number(kcal, "Калории"),
                protein=_parse_optional_number(protein, "Белки"),
                fat=_parse_optional_number(fat, "Жиры"),
                carbs=_parse_optional_number(carbs, "Углеводы"),
            )
            context["result"] = await _generate(
                fastapi_app.state.pipeline,
                fastapi_app.state.catalog,
                products,
                target,
                _parse_max_recipes(max_recipes),
            )
        except HTTPException as exc:
            context["error"] = str(exc.detail)
        except (ValidationError, ValueError) as exc:
            context["error"] = str(exc)
        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context=context,
        )

    @fastapi_app.post("/api/recipes", response_model=GenerationResponse)
    async def generate_api(payload: GenerateRequest) -> GenerationResponse:
        return await _generate(
            fastapi_app.state.pipeline,
            fastapi_app.state.catalog,
            payload.products,
            payload.target,
            payload.max_recipes,
        )

    return fastapi_app


app = create_app()
