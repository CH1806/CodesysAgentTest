import sys
import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict

from dotenv import load_dotenv

SKILLS_ROOT = Path(__file__).resolve().parents[2]

if str(SKILLS_ROOT) not in sys.path:
    sys.path.insert(0, str(SKILLS_ROOT))

from shared_llm_config import sync_fast_agent_llm_configs

from llm_client import PlanningLLMClient
from planning_core import run_planning, save_planning_outputs
from validate_inputs import load_json_file, validate_task



def load_config(config_path: Path) -> Dict[str, Any]:
    if not config_path.exists():
        raise FileNotFoundError(f"Config file does not exist: {config_path}")

    return json.loads(config_path.read_text(encoding="utf-8"))


def resolve_skill_dir() -> Path:
    """
    Resolve the installed st_planning skill directory from this runner location.

    Expected layout after development checkout or packaged installation:

        st_planning/
          scripts/run.py
          references/planning_config.json
          output/

    Therefore:

        scripts/run.py -> scripts -> st_planning

    This makes the output path packaging-friendly because it does not depend on
    the terminal working directory.
    """
    return Path(__file__).resolve().parent.parent


def sanitize_task_name_for_path(task_name: str) -> str:
    """
    Convert task.name into a safe single directory name.

    Normal AutoPLC-style names such as TEST_RISING_EDGE_COUNTER remain unchanged.

    Windows path separators, reserved characters, control characters, trailing
    dots/spaces, and reserved device names are sanitized to avoid invalid output
    directories after packaging or installation.
    """
    safe_name = re.sub(r'[<>:"/\\|?*\x00-\x1F]+', "_", task_name.strip())
    safe_name = re.sub(r"\s+", "_", safe_name)
    safe_name = safe_name.strip(" ._")

    if not safe_name:
        raise ValueError("task.name must not be empty after path sanitization")

    windows_reserved_names = {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }

    if safe_name.upper() in windows_reserved_names:
        safe_name = f"{safe_name}_task"

    return safe_name


# def resolve_plan_dir(
#     skill_dir: Path,
#     config: Dict[str, Any],
#     override_plan_dir: Optional[str],
# ) -> Path:
#     if override_plan_dir:
#         return Path(override_plan_dir).resolve()

#     planning_config = config.get("planning", {})
#     relative_plan_dir = planning_config.get(
#         "case_plan_dir",
#         "references/st_case_plan/oscat_english",
#     )

#     plan_dir = Path(relative_plan_dir)

#     if not plan_dir.is_absolute():
#         plan_dir = skill_dir / plan_dir

#     return plan_dir.resolve()


def resolve_output_dir(skill_dir: Path, task: Dict[str, Any]) -> Path:
    """
    Resolve the mandatory planning output package directory.

    Output paths are intentionally not accepted from the terminal.

    The runner always writes under the installed skill directory:

        <skill_dir>/output/<sanitized task.name>/

    Example in the current checkout:

        D:\\fast-agent-main\\fast-agent-main1111\\fast-agent-main\\.fast-agent\\skills\\st_planning\\output\\TEST_RISING_EDGE_COUNTER\\
    """
    task_name = str(task["name"]).strip()
    safe_task_name = sanitize_task_name_for_path(task_name)
    return (skill_dir / "output" / safe_task_name).resolve()


def build_client(config: Dict[str, Any]) -> PlanningLLMClient:
    model_config = config.get("model", {})
    provider_config = config.get("provider", {})
    env_config = config.get("environment", {})

    model_name = model_config.get("name")
    if not model_name:
        raise ValueError("config.model.name is required")

    provider_type = provider_config.get("type", "openai-compatible")

    if provider_type not in ["newapi", "openai-compatible", "openai"]:
        raise ValueError(
            "Unsupported provider.type. Expected one of: "
            "newapi, openai-compatible, openai"
        )

    return PlanningLLMClient(
        model=model_name,
        max_tokens=int(model_config.get("max_tokens", 16384)),
        temperature=float(model_config.get("temperature", 0.1)),
        top_p=float(model_config.get("top_p", 0.9)),
        api_key=provider_config.get("api_key"),
        base_url=provider_config.get("base_url"),
        api_key_env=env_config.get(
            "api_key_env",
            ["PLANNING_API_KEY", "API_KEY"],
        ),
        base_url_env=env_config.get(
            "base_url_env",
            ["PLANNING_BASE_URL", "BASE_URL"],
        ),
    )


def main() -> None:
    load_dotenv()

    skill_dir = resolve_skill_dir()
    default_task_path = skill_dir / "task.json"
    # default_retrieved_path = skill_dir / "retrieved_examples.json"
    default_config_path = skill_dir / "references" / "planning_config.json"

    parser = argparse.ArgumentParser(
        description="Standalone AutoPLC ST planning skill runner."
    )

    parser.add_argument(
        "--task",
        default=str(default_task_path),
        help="Path to current task JSON file. Defaults to <skill_dir>/task.json.",
    )
    # parser.add_argument(
    #     "--retrieved",
    #     required=False,
    #     default=str(default_retrieved_path) if default_retrieved_path.exists() else None,
    #     help=(
    #         "Path to retrieved examples JSON from retrieval skill. Defaults to "
    #         "<skill_dir>/retrieved_examples.json when that file exists."
    #     ),
    # )
    parser.add_argument(
        "--config",
        default=str(default_config_path),
        help=(
            "Path to planning_config.json. Defaults to "
            "<skill_dir>/references/planning_config.json."
        ),
    )
    # parser.add_argument(
    #     "--plan-dir",
    #     default=None,
    #     help="Override directory containing <CASE_NAME>.plan files.",
    # )
    # parser.add_argument(
    #     "--use-few-shots",
    #     choices=["true", "false"],
    #     default=None,
    #     help="Override config.planning.use_few_shots.",
    # )

    args = parser.parse_args()

    config_path = Path(args.config).resolve()

    sync_fast_agent_llm_configs(
        planning_config_path=config_path,
        sync_planning=True,
        sync_api_recommendation=False,
        start_path=Path(__file__),
    )

    config = load_config(config_path)

    task_path = Path(args.task).resolve()
    task = load_json_file(task_path)

    task_errors = validate_task(task)
    if task_errors:
        raise ValueError(
            "Invalid task JSON:\n" + "\n".join(f"- {e}" for e in task_errors)
        )

    output_dir = resolve_output_dir(skill_dir=skill_dir, task=task)
    output_root = output_dir.parent
    safe_task_name = output_dir.name

    # plan_dir = resolve_plan_dir(
    #     skill_dir=skill_dir,
    #     config=config,
    #     override_plan_dir=args.plan_dir,
    # )

    # if not plan_dir.exists():
        # raise FileNotFoundError(f"Plan directory does not exist: {plan_dir}")

    # if args.retrieved:
    #     retrieved_raw = load_json_file(Path(args.retrieved).resolve())
    #     retrieved_examples = normalize_retrieved_examples(retrieved_raw)
    # else:
    #     retrieved_examples = []

    # retrieved_errors = validate_retrieved_examples(retrieved_examples)

    # if retrieved_errors:
    #     raise ValueError(
    #         "Invalid retrieved examples JSON:\n"
    #         + "\n".join(f"- {e}" for e in retrieved_errors)
    #     )

    # planning_config = config.get("planning", {})

    # if args.use_few_shots is None:
    #     use_few_shots = bool(planning_config.get("use_few_shots", True))
    # else:
    #     use_few_shots = args.use_few_shots.lower() == "true"

    llm_client = build_client(config)

    result = run_planning(default_retrieved_path 
        task=task,
        llm_client=llm_client,
    )

    model_name = config.get("model", {}).get("name", "")

    save_planning_outputs(
        result=result,
        output_dir=output_dir,
        output_config=config.get("output", {}),
        model_name=model_name,
    )


    print(
        json.dumps(
            {
                "ok": True,
                "skill_dir": str(skill_dir),
                "task_name": result.get("task_name"),
                "safe_task_name": safe_task_name,
                "output_root": str(output_root),
                "output_dir": str(output_dir),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
