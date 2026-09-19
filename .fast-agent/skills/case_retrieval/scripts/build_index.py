from __future__ import annotations

import argparse
import logging
from pathlib import Path

from retrieval_core import build_index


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


def main() -> None:
    configure_logging()

    skill_root = Path(
        __file__
    ).resolve().parents[1]

    default_requirements_dir = (
        skill_root
        / "rag_data"
        / "st"
        / "st_case_requirement"
    )

    default_output_dir = (
        skill_root
        / "rag_data"
        / "st"
        / "case_index"
    )

    parser = argparse.ArgumentParser(
        description="Build local ST case retrieval index"
    )

    parser.add_argument(
        "--requirements-dir",
        default=str(default_requirements_dir),
        help="ST requirement JSON directory",
    )

    parser.add_argument(
        "--output-dir",
        default=str(default_output_dir),
        help="Output index directory",
    )

    parser.add_argument(
        "--embedding-model",
        default="BAAI/bge-small-en-v1.5",
        help="Embedding model name or local model directory",
    )

    parser.add_argument(
        "--batch-size",
        type=int,
        default=16,
        help="Embedding batch size",
    )

    parser.add_argument(
        "--max-length",
        type=int,
        default=512,
        help="Tokenizer max length",
    )

    args = parser.parse_args()

    build_index(
        requirements_dir=args.requirements_dir,
        output_dir=args.output_dir,
        embedding_model_path=args.embedding_model,
        batch_size=args.batch_size,
        embedding_max_length=args.max_length,
    )


if __name__ == "__main__":
    main()
