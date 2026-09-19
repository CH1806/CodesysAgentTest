import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple


def load_json_file(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"JSON file does not exist: {path}")

    if not path.is_file():
        raise FileNotFoundError(f"Path is not a file: {path}")

    return json.loads(path.read_text(encoding="utf-8-sig"))


def validate_task(task: Dict[str, Any]) -> List[str]:
    errors: List[str] = []

    if not isinstance(task, dict):
        return ["task JSON must be an object"]

    if not task.get("name"):
        errors.append("task JSON must contain non-empty field: name")

    if not task.get("description") and not task.get("title"):
        errors.append(
            "task JSON should contain at least one of: description, title"
        )

    return errors


# def normalize_retrieved_examples(raw: Any) -> List[Dict[str, Any]]:
#     """
#     Accept either:
#         [
#           {"name": "...", "json_desc": {...}}
#         ]

#     or:
#         {
#           "retrieved_examples": [...]
#         }

#     or:
#         {
#           "results": [...]
#         }
#     """
#     if raw is None:
#         return []

#     if isinstance(raw, list):
#         return raw

#     if isinstance(raw, dict):
#         if isinstance(raw.get("retrieved_examples"), list):
#             return raw["retrieved_examples"]

#         if isinstance(raw.get("results"), list):
#             return raw["results"]

#         if isinstance(raw.get("cases"), list):
#             return raw["cases"]

#     raise ValueError(
#         "retrieved examples JSON must be a list or contain one of: "
#         "retrieved_examples, results, cases"
#     )


# def validate_retrieved_examples(
#     examples: List[Dict[str, Any]],
# ) -> List[str]:
#     errors: List[str] = []

#     if not isinstance(examples, list):
#         return ["retrieved examples must be a list"]

#     for index, example in enumerate(examples):
#         if not isinstance(example, dict):
#             errors.append(f"retrieved example #{index} must be an object")
#             continue

#         if not example.get("name"):
#             errors.append(f"retrieved example #{index} is missing field: name")

#         if "json_desc" not in example:
#             errors.append(
#                 f"retrieved example #{index} is missing field: json_desc"
#             )

#     return errors


# def validate_plan_files(
#     examples: List[Dict[str, Any]],
#     plan_dir: Path,
# ) -> Tuple[List[str], List[str]]:
#     """
#     Returns:
#         existing_names, missing_names
#     """
#     existing_names: List[str] = []
#     missing_names: List[str] = []

#     for example in examples:
#         name = str(example.get("name", "")).strip()

#         if not name:
#             continue

#         plan_path = plan_dir / f"{name}.plan"

#         if plan_path.exists():
#             existing_names.append(name)
#         else:
#             missing_names.append(name)

#     return existing_names, missing_names


# def validate_all(
#     task_path: Path,
#     retrieved_path: Path,
#     plan_dir: Path,
# ) -> Dict[str, Any]:
#     task = load_json_file(task_path)
#     retrieved_raw = load_json_file(retrieved_path) if retrieved_path else []

#     retrieved_examples = normalize_retrieved_examples(retrieved_raw)

#     task_errors = validate_task(task)
#     retrieved_errors = validate_retrieved_examples(retrieved_examples)
#     existing_names, missing_names = validate_plan_files(
#         examples=retrieved_examples,
#         plan_dir=plan_dir,
#     )

#     return {
#         "ok": not task_errors and not retrieved_errors,
#         "task_errors": task_errors,
#         "retrieved_errors": retrieved_errors,
#         "existing_plan_names": existing_names,
#         "missing_plan_names": missing_names,
#         "plan_dir": str(plan_dir),
#     }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", required=True, help="Path to task.json")
    # parser.add_argument(
    #     "--retrieved",
    #     required=True,
    #     help="Path to retrieved_examples.json",
    # )
    # parser.add_argument(
    #     "--plan-dir",
    #     required=True,
    #     help="Directory containing <CASE_NAME>.plan files",
    # )

    args = parser.parse_args()

    result = validate_all(
        task_path=Path(args.task)
    )

    print(json.dumps(result, ensure_ascii=False, indent=2))

    if not result["ok"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
