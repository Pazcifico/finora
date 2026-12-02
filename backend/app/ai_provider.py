import json
from collections.abc import Sequence
from time import monotonic
from typing import Literal, Protocol, Self

import httpx2
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class AISettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"), extra="ignore", hide_input_in_errors=True
    )

    ai_enabled: bool = False
    ai_provider: Literal["ollama"] = "ollama"
    ollama_base_url: Literal["http://127.0.0.1:11434", "http://host.docker.internal:11434"] = (
        "http://127.0.0.1:11434"
    )
    ollama_model: str = Field(default="qwen3:4b", pattern=r"^[a-zA-Z0-9_.:-]{1,80}$")
    ai_timeout: int = Field(default=35, ge=2, le=120)
    ai_max_output_tokens: int = Field(default=64, ge=16, le=256)
    ai_context_limit: int = Field(default=4096, ge=2048, le=8192)
    ai_max_concurrent_requests: int = Field(default=1, ge=1, le=4)
    ai_rate_limit: int = Field(default=8, ge=1, le=60)

    @model_validator(mode="after")
    def validate_capacity(self) -> Self:
        if "cloud" in self.ollama_model.casefold():
            raise ValueError("Configure a local model")
        if self.ai_max_output_tokens * 4 >= self.ai_context_limit:
            raise ValueError("Output budget must fit the context")
        return self


class ProviderError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class Provider(Protocol):
    def available(self) -> bool: ...

    def recommend(self, context: dict[str, str], options: Sequence[str]) -> str: ...


class Ollama:
    def __init__(self, config: AISettings) -> None:
        self.config = config

    def request(self, path: str, data: dict[str, object] | None, timeout: int) -> object:
        deadline = monotonic() + timeout
        try:
            with (
                httpx2.Client(
                    base_url=self.config.ollama_base_url,
                    trust_env=False,
                    follow_redirects=False,
                    timeout=httpx2.Timeout(timeout, connect=2.0),
                ) as client,
                client.stream("POST" if data is not None else "GET", path, json=data) as r,
            ):
                r.raise_for_status()
                body = bytearray()
                for chunk in r.iter_bytes(chunk_size=4096):
                    if monotonic() > deadline:
                        raise ProviderError("timeout")
                    body.extend(chunk)
                    if len(body) > 65536:
                        raise ProviderError("invalid_output")
                return json.loads(body)
        except httpx2.TimeoutException as exc:
            raise ProviderError("timeout") from exc
        except httpx2.HTTPError as exc:
            raise ProviderError("unavailable") from exc
        except (ValueError, RecursionError) as exc:
            raise ProviderError("invalid_output") from exc

    def available(self) -> bool:
        try:
            result = self.request("/api/tags", None, 3)
            return isinstance(result, dict) and any(
                isinstance(model, dict) and model.get("name") == self.config.ollama_model
                for model in result.get("models", [])
            )
        except (ProviderError, TypeError):
            return False

    def recommend(self, context: dict[str, str], options: Sequence[str]) -> str:
        prompt = json.dumps({"indicators": context, "allowed": list(options)}, ensure_ascii=True)
        if len(prompt.encode()) > self.config.ai_context_limit // 2:
            raise ProviderError("context_limit")
        result = self.request(
            "/api/chat",
            {
                "model": self.config.ollama_model,
                "stream": False,
                "think": False,
                "keep_alive": "5m",
                "format": {
                    "type": "object",
                    "required": ["suggestion"],
                    "additionalProperties": False,
                    "properties": {"suggestion": {"type": "string", "enum": list(options)}},
                },
                "options": {
                    "temperature": 0,
                    "num_ctx": self.config.ai_context_limit,
                    "num_predict": self.config.ai_max_output_tokens,
                },
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "Choose an allowed financial follow-up for these indicators. "
                            "Return only the JSON object with the suggestion key."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
            },
            self.config.ai_timeout,
        )
        try:
            if not isinstance(result, dict) or result.get("done_reason") == "length":
                raise ValueError
            content = json.loads(result["message"]["content"])
            if not isinstance(content, dict) or set(content) != {"suggestion"}:
                raise ValueError
            value = content["suggestion"]
            if isinstance(value, str) and value in options:
                return value
        except (ValueError, KeyError, TypeError, RecursionError):
            pass
        raise ProviderError("invalid_output")
