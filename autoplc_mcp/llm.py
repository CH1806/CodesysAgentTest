from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


# 配置LLM，默认情况下不启用LLM。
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
                "Missing API key. Set AUTOPLC_LLM_API_KEY or configure autoplc.llm.api_key."
            )

        if not self.config.base_url:
            raise RuntimeError(
                "Missing base URL. Set AUTOPLC_LLM_BASE_URL or configure autoplc.llm.base_url."
            )

        if not self.config.model:
            raise RuntimeError(
                "Missing model. Set AUTOPLC_LLM_MODEL or configure autoplc.llm.model."
            )

        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError("The openai package is required for LLM mode.") from exc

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


def _read_mapping(path: str | Path | None) -> dict[str, Any]:
    if not path:
        return {}

    resolved = Path(path)
    if not resolved.exists():
        return {}

    with resolved.open("r", encoding="utf-8") as file:
        if resolved.suffix.lower() == ".json":
            raw = json.load(file)
        else:
            raw = yaml.safe_load(file) or {}

    return raw if isinstance(raw, dict) else {}


def _mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _model_name_from_default_model(default_model: Any) -> str:
    model = str(default_model or "").strip()
    prefix = "generic."
    if model.startswith(prefix):
        return model[len(prefix) :]
    return model

# 返回用户目录下的    .fast-agent
def _runtime_config_dir() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "codesys-app" / ".fast-agent"
    return Path.home() / "AppData" / "Local" / "codesys-app" / ".fast-agent"

# 开发阶段时候   .fast-agent的绝对路径
def _development_config_dir() -> Path:
    return Path(__file__).resolve().parent.parent / ".fast-agent"


def _default_config_paths() -> tuple[Path, Path]:
    if getattr(sys, "frozen", False):
        config_dir = _runtime_config_dir()
        return (
            config_dir / "fast-agent.yaml",
            config_dir.parent / "fast-agent-home" / "fast-agent.secrets.yaml",
        )

    config_dir = _development_config_dir()
    return config_dir / "fast-agent.yaml", config_dir / "fast-agent.secrets.yaml"


def _resolve_config_paths(
    config_path: str | Path | None,
    secrets_path: str | Path | None,
) -> tuple[str | Path | None, str | Path | None]:
    default_config_path, default_secrets_path = _default_config_paths()
    return (
        config_path or os.getenv("AUTOPLC_CONFIG_PATH") or default_config_path,
        secrets_path or os.getenv("AUTOPLC_SECRETS_PATH") or default_secrets_path,
    )


def load_llm_config(
    config_path: str | Path | None = None,
    secrets_path: str | Path | None = None,
) -> LLMConfig:
    resolved_config_path, resolved_secrets_path = _resolve_config_paths(config_path, secrets_path)
    raw = _read_mapping(resolved_config_path)
    secrets = _read_mapping(resolved_secrets_path)

    autoplc_llm = _mapping(raw.get("llm")) or _mapping(_mapping(raw.get("autoplc")).get("llm"))
    generic = _mapping(raw.get("generic"))
    secret_autoplc_llm = _mapping(_mapping(secrets.get("autoplc")).get("llm"))
    secret_generic = _mapping(secrets.get("generic"))

    def env_or_config(
        env_name: str,
        config_key: str,
        default: Any,
    ) -> Any:
        value = os.getenv(env_name)
        if value is not None:
            return value
        return autoplc_llm.get(config_key, default)

    base_url = os.getenv("AUTOPLC_LLM_BASE_URL") or str(
        autoplc_llm.get("base_url") or generic.get("base_url") or ""
    )
    api_key = os.getenv("AUTOPLC_LLM_API_KEY") or str(
        secret_autoplc_llm.get("api_key")
        or autoplc_llm.get("api_key")
        or secret_generic.get("api_key")
        or generic.get("api_key")
        or ""
    )
    model = os.getenv("AUTOPLC_LLM_MODEL") or str(
        autoplc_llm.get("model") or _model_name_from_default_model(raw.get("default_model"))
    )

    enabled_value = env_or_config(
        "AUTOPLC_LLM_ENABLED",
        "enabled",
        bool(base_url and api_key and model),
    )

    temperature_value = env_or_config(
        "AUTOPLC_LLM_TEMPERATURE",
        "temperature",
        0.1,
    )

    top_p_value = env_or_config(
        "AUTOPLC_LLM_TOP_P",
        "top_p",
        0.9,
    )

    max_tokens_value = env_or_config(
        "AUTOPLC_LLM_MAX_TOKENS",
        "max_tokens",
        4096,
    )

    timeout_value = env_or_config(
        "AUTOPLC_LLM_TIMEOUT",
        "timeout",
        120,
    )

    return LLMConfig(
        enabled=str(enabled_value).lower() not in {"0", "false", "no", "off"},
        base_url=base_url,
        api_key=api_key,
        model=model,
        temperature=float(temperature_value),
        top_p=float(top_p_value),
        max_tokens=int(max_tokens_value),
        timeout=float(timeout_value),
    )
