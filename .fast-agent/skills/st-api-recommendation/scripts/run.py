from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

SKILLS_ROOT = Path(__file__).resolve().parents[2]

if str(SKILLS_ROOT) not in sys.path:
    sys.path.insert(0, str(SKILLS_ROOT))

from shared_llm_config import sync_fast_agent_llm_configs

from api_data_loader import APIDataLoader
from api_recommendation_core import (
    BM25InstructionRetriever,
    recommend_apis,
)
from llm_client import (
    OpenAICompatibleClient,
    load_llm_config,
)
from validate_inputs import validate_input_document



LOGGER = logging.getLogger("st-api-recommendation")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Recommend CODESYS ST instructions "
            "for a PLC task."
        )
    )

    parser.add_argument(
        "--input",
        required=True,
        help="Path to input JSON file",
    )

    parser.add_argument(
        "--output",
        required=True,
        help="Path to output JSON file",
    )

    parser.add_argument(
        "--config",
        default=str(
            Path(__file__).resolve().parents[1]
            / "references"
            / "api_config.json"
        ),
        help="Path to skill configuration",
    )

    parser.add_argument(
        "--offline",
        action="store_true",
        help=(
            "Skip LLM calls and return BM25 candidates "
            "as recommendations"
        ),
    )

    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable debug logging",
    )

    return parser.parse_args()


def load_json(path: str | Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as file:
        value = json.load(file)

    if not isinstance(value, dict):
        raise ValueError(
            f"Expected a JSON object in {path}"
        )

    return value


def main() -> int:
    args = parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )

    skill_root = Path(__file__).resolve().parents[1]
    api_data_root = skill_root / "references" / "api_data"

    instruction_path = (
        api_data_root / "st_brief_keywords.jsonl"
    )
    stopwords_path = (
        api_data_root / "stopwords_english.txt"
    )
    function_usage_path = (
        api_data_root / "st_functions_usage.json"
    )

    config_path = Path(args.config).resolve()

    if not args.offline:
        sync_fast_agent_llm_configs(
            api_recommendation_config_path=config_path,
            sync_planning=False,
            sync_api_recommendation=True,
            start_path=Path(__file__),
        )

    config = load_json(config_path)
    retrieval_config = config.get("retrieval", {})

    data_loader = APIDataLoader(
        instruction_path=instruction_path,
        function_usage_path=function_usage_path,
    )

    retriever = BM25InstructionRetriever(
        instruction_path=instruction_path,
        stopwords_path=stopwords_path,
        score_threshold=float(
            retrieval_config.get(
                "score_threshold",
                50.0,
            )
        ),
        top_k=int(
            retrieval_config.get(
                "top_k",
                2,
            )
        ),
    )

    input_document = load_json(args.input)

    task, algorithm, retrieved_samples = (
        validate_input_document(input_document)
    )

    llm = None

    if not args.offline:
        llm_config = load_llm_config(config_path)
        llm = OpenAICompatibleClient(llm_config)

    result = recommend_apis(
        task=task,
        algorithm=algorithm,
        retrieved_samples=retrieved_samples,
        data_loader=data_loader,
        retriever=retriever,
        llm=llm,
    )

    result["input"] = {
        "task": task,
        "algorithm": algorithm,
        "retrieved_samples": retrieved_samples,
    }

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", encoding="utf-8") as file:
        json.dump(
            result,
            file,
            ensure_ascii=False,
            indent=2,
        )

    LOGGER.info("Wrote recommendation result to %s", output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
