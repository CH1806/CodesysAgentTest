from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import yaml

from retrieval_core import LocalCaseRetriever


LOGGER = logging.getLogger("case_retrieval")


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format=(
            "%(asctime)s "
            "[%(levelname)s] "
            "%(name)s: "
            "%(message)s"
        ),
    )


def load_yaml_config(
    config_path: str | Path,
) -> tuple[dict, Path]:
    """
    加载 YAML 配置，并返回配置和配置文件所在目录。
    """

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
    """
    相对路径以 config 文件所在目录为基准解析。
    """

    path = Path(value)

    if path.is_absolute():
        return path

    return (
        base_dir / path
    ).resolve()


def load_task(
    task_path: str | Path,
) -> dict:
    task_path = Path(
        task_path
    )

    if not task_path.exists():
        raise FileNotFoundError(
            f"Task file not found: {task_path}"
        )

    with task_path.open(
        "r",
        encoding="utf-8-sig",
    ) as file:
        task = json.load(file)

    if not isinstance(task, dict):
        raise ValueError(
            "Task JSON must be an object"
        )

    return task


def write_json(
    path: Path,
    data,
) -> None:
    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with path.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=2,
        )


def main() -> None:
    configure_logging()

    parser = argparse.ArgumentParser(
        description=(
            "Standalone AutoPLC-compatible "
            "ST case retrieval"
        )
    )

    parser.add_argument(
        "--task",
        required=True,
        help="Input task JSON",
    )

    parser.add_argument(
        "--output-dir",
        required=True,
        help="Output artifact directory",
    )

    parser.add_argument(
        "--config",
        default=str(
            Path(__file__).resolve().parents[1]
            / "references"
            / "retrieval_config.yaml"
        ),
        help="Retrieval YAML config",
    )

    args = parser.parse_args()

    config, config_dir = load_yaml_config(
        args.config
    )

    retrieval_config = config.get(
        "retrieval",
        {},
    )

    embedding_config = config.get(
        "embedding",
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

    embedding_model = str(
        retrieval_config[
            "embedding_model"
        ]
    )

    retriever = LocalCaseRetriever(
        index_dir=index_dir,
        requirements_dir=requirements_dir,
        code_dir=code_dir,
        embedding_model_path=embedding_model,
        top_k=int(
            retrieval_config.get(
                "case_top_k",
                3,
            )
        ),
        candidate_k=int(
            retrieval_config.get(
                "case_candidate_k",
                20,
            )
        ),
        rrf_k=int(
            retrieval_config.get(
                "rrf_k",
                60,
            )
        ),
        embedding_max_length=int(
            embedding_config.get(
                "max_length",
                512,
            )
        ),
    )

    task = load_task(
        args.task
    )

    alternatives = retrieval_config.get(
        "case_alternatives",
        [],
    )

    examples, metadata = retriever.retrieve(
        task=task,
        alternatives=alternatives,
    )

    output_dir = Path(
        args.output_dir
    ).resolve()

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    write_json(
        output_dir / "retrieved_examples.json",
        examples,
    )

    write_json(
        output_dir / "retrieval_meta.json",
        metadata,
    )

    LOGGER.info(
        "Retrieved cases: %s",
        metadata["final_case_names"],
    )

    LOGGER.info(
        "Output examples: %s",
        output_dir / "retrieved_examples.json",
    )

    LOGGER.info(
        "Output metadata: %s",
        output_dir / "retrieval_meta.json",
    )


if __name__ == "__main__":
    main()
