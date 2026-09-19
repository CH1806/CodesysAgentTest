from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import yaml


def load_config(
    config_path: str | Path,
) -> tuple[dict, Path]:
    config_path = Path(
        config_path
    ).resolve()

    with config_path.open(
        "r",
        encoding="utf-8",
    ) as file:
        config = yaml.safe_load(file) or {}

    return config, config_path.parent


def resolve_path(
    value: str | Path,
    base_dir: Path,
) -> Path:
    path = Path(value)

    if path.is_absolute():
        return path

    return (
        base_dir / path
    ).resolve()


def fail(message: str) -> None:
    print(f"[ERROR] {message}")
    raise SystemExit(1)


def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--task",
        required=True,
    )

    parser.add_argument(
        "--config",
        default=str(
            Path(__file__).resolve().parents[1]
            / "references"
            / "retrieval_config.yaml"
        ),
    )

    args = parser.parse_args()

    task_path = Path(
        args.task
    ).resolve()

    if not task_path.exists():
        fail(
            f"Task file does not exist: {task_path}"
        )

    try:
        with task_path.open(
            "r",
            encoding="utf-8-sig",
        ) as file:
            task = json.load(file)
    except Exception as exc:
        fail(
            f"Failed to parse task JSON: {exc}"
        )

    if not isinstance(task, dict):
        fail(
            "Task JSON must be an object"
        )

    name = task.get("name")
    description = task.get("description")

    if not isinstance(name, str) or not name.strip():
        fail(
            "task.name must be a non-empty string"
        )

    if not isinstance(
        description,
        str,
    ) or not description.strip():
        fail(
            "task.description must be a non-empty string"
        )

    for field_name in [
        "input",
        "output",
        "in/out",
    ]:
        if field_name in task:
            value = task[field_name]

            if not isinstance(
                value,
                (list, dict),
            ):
                fail(
                    f"task.{field_name} must be a list or object"
                )

    config, config_dir = load_config(
        args.config
    )

    retrieval_config = config.get(
        "retrieval",
        {},
    )

    requirements_dir = resolve_path(
        retrieval_config[
            "requirements_dir"
        ],
        config_dir,
    )

    code_dir = resolve_path(
        retrieval_config[
            "code_dir"
        ],
        config_dir,
    )

    index_dir = resolve_path(
        retrieval_config[
            "index_dir"
        ],
        config_dir,
    )

    required_directories = {
        "requirements_dir": requirements_dir,
        "code_dir": code_dir,
        "index_dir": index_dir,
    }

    for label, directory in (
        required_directories.items()
    ):
        if not directory.exists():
            fail(
                f"{label} does not exist: {directory}"
            )

    documents_path = (
        index_dir / "documents.json"
    )

    tokens_path = (
        index_dir / "bm25_tokens.json"
    )

    embeddings_path = (
        index_dir / "embeddings.npy"
    )

    for path in [
        documents_path,
        tokens_path,
        embeddings_path,
    ]:
        if not path.exists():
            fail(
                f"Missing index file: {path}"
            )

    try:
        with documents_path.open(
            "r",
            encoding="utf-8",
        ) as file:
            documents = json.load(file)

        with tokens_path.open(
            "r",
            encoding="utf-8",
        ) as file:
            tokens = json.load(file)

        embeddings = np.load(
            embeddings_path
        )
    except Exception as exc:
        fail(
            f"Failed to load index files: {exc}"
        )

    if not isinstance(documents, list):
        fail(
            "documents.json must be a list"
        )

    if not isinstance(tokens, list):
        fail(
            "bm25_tokens.json must be a list"
        )

    if len(documents) != len(tokens):
        fail(
            "documents.json and bm25_tokens.json "
            f"length mismatch: {len(documents)} vs {len(tokens)}"
        )

    if len(documents) != embeddings.shape[0]:
        fail(
            "documents.json and embeddings.npy "
            f"length mismatch: {len(documents)} vs {embeddings.shape[0]}"
        )

    case_alternatives = retrieval_config.get(
        "case_alternatives",
        [],
    )

    for case_name in case_alternatives:
        requirement_path = (
            requirements_dir / f"{case_name}.json"
        )

        if not requirement_path.exists():
            print(
                "[WARN] fallback requirement missing: "
                f"{requirement_path}"
            )

        code_path = (
            code_dir / f"{case_name}.st"
        )

        if not code_path.exists():
            print(
                "[WARN] fallback ST code missing: "
                f"{code_path}"
            )

    print("[OK] task.json is valid")
    print("[OK] RAG directories exist")
    print("[OK] retrieval index files exist")
    print(
        f"[OK] index document count: {len(documents)}"
    )
    print(
        f"[OK] embedding shape: {embeddings.shape}"
    )


if __name__ == "__main__":
    main()

           
