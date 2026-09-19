import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from openai import OpenAI


def _first_existing_env(env_names: List[str]) -> Optional[str]:
    for env_name in env_names:
        value = os.getenv(env_name)
        if value:
            value = value.strip()
            if value:
                return value
    return None


class PlanningLLMClient:
    """
    Minimal OpenAI-compatible client for the standalone ST planning skill.

    This client supports NewAPI or any OpenAI-compatible aggregation platform.

    Priority for api_key/base_url:
        1. Explicit values from planning_config.json provider section
        2. Environment variables
        3. OpenAI SDK default behavior for base_url
    """

    def __init__(
        self,
        model: str,
        max_tokens: int = 16384,
        temperature: float = 0.1,
        top_p: float = 0.9,
        api_key_env: Optional[List[str]] = None,
        base_url_env: Optional[List[str]] = None,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        log_dir: Optional[Path] = None,
    ) -> None:
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.top_p = top_p
        self.log_dir = log_dir

        api_key_env = api_key_env or ["PLANNING_API_KEY", "API_KEY"]
        base_url_env = base_url_env or ["PLANNING_BASE_URL", "BASE_URL"]

        resolved_api_key = self._clean_value(api_key) or _first_existing_env(api_key_env)
        resolved_base_url = self._clean_value(base_url) or _first_existing_env(base_url_env)

        if not resolved_api_key:
            raise EnvironmentError(
                "Missing API key. Please set provider.api_key in planning_config.json "
                "or set one of these environment variables: "
                + ", ".join(api_key_env)
            )

        if resolved_base_url:
            self.client = OpenAI(
                api_key=resolved_api_key,
                base_url=resolved_base_url,
            )
        else:
            self.client = OpenAI(
                api_key=resolved_api_key,
            )

    @staticmethod
    def _clean_value(value: Optional[str]) -> Optional[str]:
        if value is None:
            return None

        value = str(value).strip()

        if not value:
            return None

        placeholder_values = {
            "你的NewAPI_API_KEY",
            "你的newapi_api_key",
            "your_api_key",
            "YOUR_API_KEY",
            "sk-...",
            "https://你的newapi域名/v1",
            "your_base_url",
            "YOUR_BASE_URL"
        }

        if value in placeholder_values:
            return None

        return value

    def call(
        self,
        messages: List[Dict[str, str]],
        task_name: str = "default",
        role_name: str = "planner",
        model: Optional[str] = None,
    ) -> Any:
        """
        Call OpenAI-compatible chat completion endpoint.
        """
        selected_model = model or self.model

        response = self.client.chat.completions.create(
            model=selected_model,
            messages=messages,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            top_p=self.top_p,
            stream=False,
        )

        return response
