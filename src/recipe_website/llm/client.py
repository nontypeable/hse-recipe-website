from typing import Any, Protocol, TypeVar

import httpx
from ollama import AsyncClient, ResponseError
from pydantic import BaseModel, ValidationError

ModelT = TypeVar("ModelT", bound=BaseModel)


class LLMError(RuntimeError):
    pass


class LLMClient(Protocol):
    async def complete(
        self,
        *,
        system: str,
        user: str,
        response_model: type[ModelT],
        num_predict: int | None = None,
    ) -> ModelT: ...


class OllamaClient:
    def __init__(
        self,
        *,
        model: str,
        host: str = "http://localhost:11434",
        timeout: float = 120.0,
        temperature: float = 0.2,
        attempts: int = 2,
        think: bool = False,
        client: AsyncClient | None = None,
    ) -> None:
        if attempts < 1:
            raise ValueError("attempts должно быть не меньше 1")
        if timeout <= 0:
            raise ValueError("timeout должен быть положительным")
        self._model = model
        self._host = host
        self._timeout = timeout
        self._temperature = temperature
        self._attempts = attempts
        self._think = think
        self._client = client or AsyncClient(host=host, timeout=timeout)

    async def complete(
        self,
        *,
        system: str,
        user: str,
        response_model: type[ModelT],
        num_predict: int | None = None,
    ) -> ModelT:
        schema = response_model.model_json_schema()
        prompt = user
        last_error = ""
        for attempt in range(1, self._attempts + 1):
            if attempt > 1:
                prompt = (
                    f"{user}\n\n"
                    "Предыдущий ответ не прошёл проверку JSON-схемой. "
                    "Верни только валидный JSON без пояснений и markdown."
                )
            try:
                response = await self._client.chat(
                    model=self._model,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": prompt},
                    ],
                    format=schema,
                    think=self._think,
                    options=self._options(num_predict),
                    stream=False,
                )
            except ResponseError as exc:
                if exc.status_code == 404:
                    raise LLMError(
                        f"Модель «{self._model}» не найдена в Ollama. "
                    ) from exc
                raise LLMError(
                    f"Ollama вернула ошибку {exc.status_code}: {exc.error}"
                ) from exc
            except ConnectionError as exc:
                raise LLMError(
                    f"Не удалось подключиться к Ollama по адресу {self._host}. "
                    "Убедитесь, что сервер запущен: ollama serve"
                ) from exc
            except httpx.TimeoutException as exc:
                raise LLMError(
                    f"Ollama не ответила за {self._timeout:.0f} с. Попробуйте ещё раз."
                ) from exc
            except httpx.HTTPError as exc:
                raise LLMError(f"Сетевая ошибка при обращении к Ollama: {exc}") from exc

            content = response.message.content
            if not content:
                last_error = "пустой ответ модели"
                continue
            try:
                return response_model.model_validate_json(content)
            except ValidationError as exc:
                last_error = str(exc)
        raise LLMError(
            f"Ollama вернула ответ, не соответствующий схеме {response_model.__name__}: {last_error}"
        )

    def _options(self, num_predict: int | None) -> dict[str, Any]:
        options: dict[str, Any] = {"temperature": self._temperature}
        if num_predict is not None:
            options["num_predict"] = num_predict
        return options
