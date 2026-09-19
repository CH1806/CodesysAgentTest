from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class LLMConfig:
    enabled: bool = True
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    temperature: float = 0.1
    top_p: float = 0.9
    max_tokens: int = 4096
    timeout: float = 120.0


class OpenAICompatibleClient:
    """Minimal OpenAI-compatible client for NewAPI and similar gateways."""

    def __init__(self, config: LLMConfig) -> None:
        self.config = config
        self._client: Any = None

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client

        if not self.config.enabled:
            raise RuntimeError("LLM is disabled")

        if not self.config.api_key:
            raise RuntimeError(
                "Missing API key. Set ST_API_KEY or API_KEY."
            )

        if not self.config.base_url:
            raise RuntimeError(
                "Missing base URL. Set ST_API_BASE_URL or BASE_URL."
            )

        if not self.config.model:
            raise RuntimeError(
                "Missing model. Set ST_API_MODEL or configure llm.model."
            )

        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError(
                "The openai package is required for LLM mode."
            ) from exc

        self._client = OpenAI(
            api_key=self.config.api_key,
            base_url=self.config.base_url,
            timeout=self.config.timeout,
        )
        return self._client

    def complete(self, messages: list[dict[str, str]]) -> str:
        client = self._get_client()

        response = client.chat.completions.create(
            model=self.config.model,
            messages=messages,
            temperature=self.config.temperature,
            top_p=self.config.top_p,
            max_tokens=self.config.max_tokens,
            stream=False,
        )

        content = response.choices[0].message.content

        if not content:
            raise RuntimeError("LLM returned empty content")

        return str(content)


def load_llm_config(config_path: str | Path) -> LLMConfig:
    path = Path(config_path)

    with path.open("r", encoding="utf-8") as file:
        raw = json.load(file)

    llm = raw.get("llm", {})

    def env_or_config(
        env_name: str,
        config_key: str,
        default: Any,
    ) -> Any:
        value = os.getenv(env_name)
        if value is not None:
            return value
        return llm.get(config_key, default)

    enabled_value = env_or_config(
        "ST_API_LLM_ENABLED",
        "enabled",
        True,
    )

    temperature_value = env_or_config(
        "ST_API_TEMPERATURE",
        "temperature",
        0.1,
    )

    top_p_value = env_or_config(
        "ST_API_TOP_P",
        "top_p",
        0.9,
    )

    max_tokens_value = env_or_config(
        "ST_API_MAX_TOKENS",
        "max_tokens",
        4096,
    )

    timeout_value = env_or_config(
        "ST_API_TIMEOUT",
        "timeout",
        120,
    )

    return LLMConfig(
        enabled=str(enabled_value).lower()
        not in {"0", "false", "no", "off"},
        base_url=(
            os.getenv("ST_API_BASE_URL")
            or os.getenv("BASE_URL")
            or llm.get("base_url", "")
        ),
        api_key=(
            os.getenv("ST_API_KEY")
            or os.getenv("API_KEY")
            or llm.get("api_key", "")
        ),
        model=(
            os.getenv("ST_API_MODEL")
            or llm.get("model", "")
        ),
        temperature=float(temperature_value),
        top_p=float(top_p_value),
        max_tokens=int(max_tokens_value),
        timeout=float(timeout_value),
    )
