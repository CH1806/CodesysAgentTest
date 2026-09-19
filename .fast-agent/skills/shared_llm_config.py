from __future__ import annotations

import argparse
import json
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml


@dataclass(frozen=True)
class FastAgentLLMConfig:
    provider: str
    model: str
    base_url: str
    api_key: str


def find_fast_agent_dir(start_path: Path | None = None) -> Path:
    """
    Find the nearest .fast-agent directory by walking upward from start_path.
    """
    current = (start_path or Path(__file__)).resolve()

    if current.is_file():
        current = current.parent

    for path in [current, *current.parents]:
        if path.name == ".fast-agent" and (path / "fast-agent.yaml").exists():
            return path

        candidate = path / ".fast-agent"
        if (candidate / "fast-agent.yaml").exists():
            return candidate

    raise FileNotFoundError(
        f"Could not find .fast-agent/fast-agent.yaml from {current}"
    )


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """
    Recursively merge override into base. override wins.
    """
    merged = dict(base)

    for key, value in override.items():
        base_value = merged.get(key)

        if isinstance(base_value, dict) and isinstance(value, dict):
            merged[key] = deep_merge(base_value, value)
        else:
            merged[key] = value

    return merged


def load_yaml_object(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}

    with path.open("r", encoding="utf-8") as file:
        value = yaml.safe_load(file)

    if value is None:
        return {}

    if not isinstance(value, dict):
        raise ValueError(f"Expected YAML object in {path}")

    return value


def split_model_spec(model_spec: str) -> tuple[str, str]:
    """
    Convert:
        generic.gemini-3-flash-preview
        generic.gemini-3-flash-preview?reasoning=high

    Into:
        ("generic", "gemini-3-flash-preview")
    """
    clean_spec = model_spec.strip()

    if not clean_spec:
        raise ValueError("fast-agent default_model is empty")

    clean_spec = clean_spec.split("?", 1)[0]

    if "." not in clean_spec:
        raise ValueError(
            "fast-agent default_model must use '<provider>.<model>' format, "
            f"got: {model_spec}"
        )

    provider, model = clean_spec.split(".", 1)

    provider = provider.strip()
    model = model.strip()

    if not provider or not model:
        raise ValueError(
            "fast-agent default_model must use '<provider>.<model>' format, "
            f"got: {model_spec}"
        )

    return provider, model


def load_fast_agent_llm_config(
    start_path: Path | None = None,
) -> FastAgentLLMConfig:
    fast_agent_dir = find_fast_agent_dir(start_path)

    config_path = fast_agent_dir / "fast-agent.yaml"
    secrets_path = fast_agent_dir / "fast-agent.secrets.yaml"

    config = load_yaml_object(config_path)
    secrets = load_yaml_object(secrets_path)

    merged = deep_merge(config, secrets)

    model_spec = merged.get("default_model")

    if not isinstance(model_spec, str):
        raise ValueError(
            f"Missing or invalid default_model in {config_path}"
        )

    provider, model = split_model_spec(model_spec)

    provider_config = merged.get(provider)

    if not isinstance(provider_config, dict):
        raise ValueError(
            f"Missing provider section '{provider}' in fast-agent config"
        )

    base_url = provider_config.get("base_url")
    api_key = provider_config.get("api_key")

    if not isinstance(base_url, str) or not base_url.strip():
        raise ValueError(
            f"Missing {provider}.base_url in fast-agent config"
        )

    if not isinstance(api_key, str) or not api_key.strip():
        raise ValueError(
            f"Missing {provider}.api_key in fast-agent secrets/config"
        )

    return FastAgentLLMConfig(
        provider=provider,
        model=model,
        base_url=base_url.strip(),
        api_key=api_key.strip(),
    )


def load_json_object(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Config file does not exist: {path}")

    with path.open("r", encoding="utf-8") as file:
        value = json.load(file)

    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object in {path}")

    return value


def write_json_object_atomic(path: Path, value: dict[str, Any]) -> None:
    """
    Write JSON atomically to avoid corrupting config files on partial writes.
    """
    path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        delete=False,
        dir=str(path.parent),
        suffix=".tmp",
    ) as file:
        json.dump(value, file, ensure_ascii=False, indent=2)
        file.write("\n")
        temp_path = Path(file.name)

    temp_path.replace(path)


def sync_planning_config(
    config_path: Path,
    llm_config: FastAgentLLMConfig | None = None,
    start_path: Path | None = None,
) -> None:
    """
    Update st_planning/references/planning_config.json using fast-agent config.
    """
    resolved_llm_config = llm_config or load_fast_agent_llm_config(start_path)

    config = load_json_object(config_path)

    model_config = config.get("model")
    if not isinstance(model_config, dict):
        model_config = {}

    provider_config = config.get("provider")
    if not isinstance(provider_config, dict):
        provider_config = {}

    model_config["name"] = resolved_llm_config.model

    provider_config["type"] = resolved_llm_config.provider
    provider_config["base_url"] = resolved_llm_config.base_url
    provider_config["api_key"] = resolved_llm_config.api_key

    config["model"] = model_config
    config["provider"] = provider_config

    write_json_object_atomic(config_path, config)


def sync_api_recommendation_config(
    config_path: Path,
    llm_config: FastAgentLLMConfig | None = None,
    start_path: Path | None = None,
) -> None:
    """
    Update st-api-recommendation/references/api_config.json using fast-agent config.
    """
    resolved_llm_config = llm_config or load_fast_agent_llm_config(start_path)

    config = load_json_object(config_path)

    llm_section = config.get("llm")
    if not isinstance(llm_section, dict):
        llm_section = {}

    llm_section["base_url"] = resolved_llm_config.base_url
    llm_section["api_key"] = resolved_llm_config.api_key
    llm_section["model"] = resolved_llm_config.model

    config["llm"] = llm_section

    write_json_object_atomic(config_path, config)


def default_planning_config_path(start_path: Path | None = None) -> Path:
    fast_agent_dir = find_fast_agent_dir(start_path)
    return (
        fast_agent_dir
        / "skills"
        / "st_planning"
        / "references"
        / "planning_config.json"
    )


def default_api_recommendation_config_path(
    start_path: Path | None = None,
) -> Path:
    fast_agent_dir = find_fast_agent_dir(start_path)
    return (
        fast_agent_dir
        / "skills"
        / "st-api-recommendation"
        / "references"
        / "api_config.json"
    )


def sync_fast_agent_llm_configs(
    *,
    planning_config_path: Path | None = None,
    api_recommendation_config_path: Path | None = None,
    sync_planning: bool = True,
    sync_api_recommendation: bool = True,
    start_path: Path | None = None,
) -> FastAgentLLMConfig:
    """
    Sync fast-agent LLM settings into skill config JSON files.

    By default, syncs both skill config files.

    In each skill runner, prefer syncing only that skill's config by passing:
        sync_planning=True, sync_api_recommendation=False
    or:
        sync_planning=False, sync_api_recommendation=True
    """
    llm_config = load_fast_agent_llm_config(start_path)

    if sync_planning:
        target = planning_config_path or default_planning_config_path(start_path)
        sync_planning_config(
            config_path=target,
            llm_config=llm_config,
            start_path=start_path,
        )

    if sync_api_recommendation:
        target = (
            api_recommendation_config_path
            or default_api_recommendation_config_path(start_path)
        )
        sync_api_recommendation_config(
            config_path=target,
            llm_config=llm_config,
            start_path=start_path,
        )

    return llm_config


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Sync fast-agent default LLM config into skill JSON config files."
        )
    )
    parser.add_argument(
        "--planning-config",
        default=None,
        help="Path to st_planning planning_config.json.",
    )
    parser.add_argument(
        "--api-config",
        default=None,
        help="Path to st-api-recommendation api_config.json.",
    )
    parser.add_argument(
        "--planning-only",
        action="store_true",
        help="Only sync st_planning config.",
    )
    parser.add_argument(
        "--api-only",
        action="store_true",
        help="Only sync st-api-recommendation config.",
    )

    args = parser.parse_args()

    if args.planning_only and args.api_only:
        raise ValueError("Cannot use --planning-only and --api-only together.")

    sync_planning = not args.api_only
    sync_api_recommendation = not args.planning_only

    llm_config = sync_fast_agent_llm_configs(
        planning_config_path=(
            Path(args.planning_config).resolve()
            if args.planning_config
            else None
        ),
        api_recommendation_config_path=(
            Path(args.api_config).resolve()
            if args.api_config
            else None
        ),
        sync_planning=sync_planning,
        sync_api_recommendation=sync_api_recommendation,
        start_path=Path(__file__),
    )

    print(
        json.dumps(
            {
                "ok": True,
                "provider": llm_config.provider,
                "model": llm_config.model,
                "base_url": llm_config.base_url,
                "synced_planning": sync_planning,
                "synced_api_recommendation": sync_api_recommendation,
            },
            ensure_ascii=False,
            indent=2,
        )
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
