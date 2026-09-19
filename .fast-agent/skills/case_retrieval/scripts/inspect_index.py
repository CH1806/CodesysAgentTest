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

    if not config_path.exists():
        raise FileNotFoundError(
            f"Config file not found: {config_path}"
        )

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


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inspect local ST case retrieval index"
    )

    parser.add_argument(
        "--config",
        default=str(
            Path(__file__).resolve().parents[1]
            / "references"
            / "retrieval_config.yaml"
        ),
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=10,
    )

    args = parser.parse_args()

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

    documents_path = (
        index_dir / "documents.json"
    )

    tokens_path = (
        index_dir / "bm25_tokens.json"
    )

    embeddings_path = (
        index_dir / "embeddings.npy"
    )

    print("Config:")
    print(f"  requirements_dir: {requirements_dir}")
    print(f"  code_dir:         {code_dir}")
    print(f"  index_dir:        {index_dir}")
    print(
        "  embedding_model:  "
        f"{retrieval_config.get('embedding_model')}"
    )
    print(
        "  case_top_k:       "
        f"{retrieval_config.get('case_top_k')}"
    )
    print(
        "  case_candidate_k: "
        f"{retrieval_config.get('case_candidate_k')}"
    )
    print(
        "  rrf_k:            "
        f"{retrieval_config.get('rrf_k')}"
    )
    print()

    for path in [
        documents_path,
        tokens_path,
        embeddings_path,
    ]:
        print(
            "[OK] " if path.exists() else "[MISSING] ",
            path,
            sep="",
        )

    if not documents_path.exists():
        raise SystemExit(1)

    if not tokens_path.exists():
        raise SystemExit(1)

    if not embeddings_path.exists():
        raise SystemExit(1)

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

    print()
    print(f"Number of documents: {len(documents)}")
    print(f"Number of token rows: {len(tokens)}")
    print(f"Embedding shape: {embeddings.shape}")

    if (
        len(documents) != len(tokens)
        or len(documents) != embeddings.shape[0]
    ):
        print()
        print("[ERROR] Index file lengths do not match")
        raise SystemExit(1)

    print()
    print(
        f"First {min(args.limit, len(documents))} cases:"
    )

    missing_requirement_count = 0
    missing_code_count = 0

    for index, document in enumerate(
        documents[:args.limit],
        start=1,
    ):
        name = document.get("name")

        requirement_path = (
            requirements_dir / f"{name}.json"
        )

        code_path = (
            code_dir / f"{name}.st"
        )

        requirement_exists = (
            requirement_path.exists()
        )

        code_exists = code_path.exists()

        if not requirement_exists:
            missing_requirement_count += 1

        if not code_exists:
            missing_code_count += 1

        print(
            f"  {index}. {name} | "
            f"requirement={'yes' if requirement_exists else 'no'} | "
            f"code={'yes' if code_exists else 'no'}"
        )

    print()
    print("Fallback alternatives:")

    for case_name in retrieval_config.get(
        "case_alternatives",
        [],
    ):
        requirement_path = (
            requirements_dir / f"{case_name}.json"
        )

        code_path = (
            code_dir / f"{case_name}.st"
        )

        print(
            f"  - {case_name}: "
            f"requirement={'yes' if requirement_path.exists() else 'no'}, "
            f"code={'yes' if code_path.exists() else 'no'}"
        )

    print()
    print(
        "Inspection completed."
    )


if __name__ == "__main__":
    main()
