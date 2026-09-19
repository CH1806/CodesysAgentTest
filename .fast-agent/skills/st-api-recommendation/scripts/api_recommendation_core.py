from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Callable

from api_data_loader import APIDataLoader
from llm_client import OpenAICompatibleClient

logger = logging.getLogger(__name__)


EXTRACT_TYPE_SYSTEM_PROMPT = """
You are an expert CODESYS Structured Text PLC programmer.

Read the task requirement and the control logic plan.
Identify complex data types or special ST constructs that may require
dedicated IEC or CODESYS instructions.

Examples include:
DATE, DATE_AND_TIME, TIME, TON, TOF, TP, ARRAY, POINTER,
STRING, WSTRING, REFERENCE, STRUCT, UNION, VARIANT.

Return only a JSON array of strings.
If there are no relevant complex types, return [].
""".strip()


EXTRACT_TYPE_USER_PROMPT = """
## Task Requirement

{requirement}

## Control Logic Plan

{algorithm}
""".strip()


FILTER_SYSTEM_PROMPT = """
You are a senior PLC software engineer.

Your task is to select the minimal set of indispensable existing ST
instructions needed to implement the task.

Use Occam's razor:
- Do not select an instruction that is not necessary.
- Prefer instructions whose functional summary and usage context match
  the requirement or control logic.
- Only select instruction names from the candidate list.

Return only a JSON array of instruction-name strings.
Do not include explanations or Markdown.
""".strip()


FILTER_USER_PROMPT = """
## Task Requirement

{requirement}

## Control Logic Plan

{algorithm}

## Candidate Instructions

{functions_json}
""".strip()


def task_to_text(task: dict[str, Any]) -> str:
    description = task.get("description", "")
    if description:
        return str(description)

    return json.dumps(
        task,
        ensure_ascii=False,
        sort_keys=True,
    )


def parse_json_value(content: str) -> Any:
    """Parse raw JSON or JSON inside a Markdown code fence."""

    text = content.strip()

    fenced = re.search(
        r"```(?:json)?\s*(.*?)\s*```",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )

    if fenced:
        text = fenced.group(1).strip()

    return json.loads(text)


def parse_string_list(content: str) -> list[str]:
    value = parse_json_value(content)

    if not isinstance(value, list):
        raise ValueError("LLM output must be a JSON array")

    return [
        str(item)
        for item in value
        if isinstance(item, (str, int, float))
    ]


class BM25InstructionRetriever:
    def __init__(
        self,
        instruction_path: str | Path,
        stopwords_path: str | Path,
        score_threshold: float = 50.0,
        top_k: int = 2,
    ) -> None:
        try:
            import jieba
            from rank_bm25 import BM25Okapi
        except ImportError as exc:
            raise RuntimeError(
                "BM25 retrieval requires jieba and rank_bm25"
            ) from exc

        self._jieba = jieba
        self._bm25_type = BM25Okapi

        with Path(stopwords_path).open(
            "r",
            encoding="utf-8",
        ) as file:
            self.stopwords = {
                line.strip()
                for line in file
                if line.strip()
            }

        self.instructions: list[dict[str, Any]] = []

        with Path(instruction_path).open(
            "r",
            encoding="utf-8",
        ) as file:
            for line in file:
                line = line.strip()
                if line:
                    self.instructions.append(json.loads(line))

        self.instruction_names = [
            str(item["instruction_name"])
            for item in self.instructions
        ]

        self.bm25_models: dict[str, Any] = {}

        for channel in ("keywords", "summary", "usage"):
            documents = [
                self._tokenize(self._channel_text(item, channel))
                for item in self.instructions
            ]
            self.bm25_models[channel] = BM25Okapi(documents)

        self.score_threshold = score_threshold
        self.top_k = top_k

    def _channel_text(
        self,
        instruction: dict[str, Any],
        channel: str,
    ) -> str | list[str]:
        if channel == "keywords":
            return instruction.get("generated_keywords", [])

        brief = instruction.get("generated_brief", {})

        if channel == "summary":
            return str(brief.get("functional_summary", ""))

        if channel == "usage":
            return str(brief.get("usage_context", ""))

        raise ValueError(f"Unknown BM25 channel: {channel}")

    def _tokenize(self, content: str | list[str]) -> list[str]:
        if isinstance(content, list):
            content = ".".join(str(item) for item in content)

        tokens = self._jieba.cut(str(content).lower())

        return [
            token
            for token in tokens
            if token.strip() and token not in self.stopwords
        ]

    def query_multi_channel(self, query: str) -> list[str]:
        matched: set[str] = set()

        sentences = [
            item.strip()
            for item in re.split(r"[；;。\n]+", query)
            if item.strip()
        ]

        for sentence in sentences:
            tokens = self._tokenize(sentence)

            for bm25 in self.bm25_models.values():
                scores = bm25.get_scores(tokens)

                candidates = [
                    (self.instruction_names[index], score)
                    for index, score in enumerate(scores)
                    if score > self.score_threshold
                ]

                candidates.sort(
                    key=lambda item: item[1],
                    reverse=True,
                )

                matched.update(
                    name
                    for name, _score in candidates[: self.top_k]
                )

        return sorted(matched)

    def query_api_by_type(
        self,
        complex_types: list[str],
    ) -> list[str]:
        normalized_types = [
            item.lower()
            .replace("[*]", "")
            .replace("_", "")
            for item in complex_types
        ]

        matched: set[str] = set()

        for instruction in self.instructions:
            name = str(instruction["instruction_name"])
            serialized = (
                json.dumps(
                    instruction,
                    ensure_ascii=False,
                )
                .lower()
                .replace("_", "")
            )

            if any(
                type_name in serialized
                for type_name in normalized_types
            ):
                matched.add(name)

        return sorted(matched)


def extract_complex_types(
    task: dict[str, Any],
    algorithm: str,
    llm: OpenAICompatibleClient,
) -> list[str]:
    messages = [
        {
            "role": "system",
            "content": EXTRACT_TYPE_SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": EXTRACT_TYPE_USER_PROMPT.format(
                requirement=task_to_text(task),
                algorithm=algorithm or "",
            ),
        },
    ]

    response = llm.complete(messages)
    return parse_string_list(response)


def filter_relevant_functions(
    task: dict[str, Any],
    algorithm: str,
    candidates: list[dict[str, Any]],
    llm: OpenAICompatibleClient,
) -> list[str]:
    messages = [
        {
            "role": "system",
            "content": FILTER_SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": FILTER_USER_PROMPT.format(
                requirement=task_to_text(task),
                algorithm=algorithm or "",
                functions_json=json.dumps(
                    candidates,
                    ensure_ascii=False,
                    indent=2,
                ),
            ),
        },
    ]

    response = llm.complete(messages)
    return parse_string_list(response)


def recommend_apis(
    task: dict[str, Any],
    algorithm: str,
    retrieved_samples: list[str],
    data_loader: APIDataLoader,
    retriever: BM25InstructionRetriever,
    llm: OpenAICompatibleClient | None,
    *,
    llm_fallback: Callable[
        [list[dict[str, Any]]],
        list[str],
    ] | None = None,
) -> dict[str, Any]:
    candidates: set[str] = set()

    description = str(task.get("description", ""))

    candidates.update(
        retriever.query_multi_channel(description)
    )

    if algorithm:
        candidates.update(
            retriever.query_multi_channel(algorithm)
        )

    complex_types: list[str] = []

    if llm is not None:
        try:
            complex_types = extract_complex_types(
                task,
                algorithm,
                llm,
            )
        except Exception:
            logger.exception(
                "Failed to extract complex types"
            )

    if complex_types:
        candidates.update(
            retriever.query_api_by_type(complex_types)
        )

    candidate_names = sorted(candidates)
    candidate_details = data_loader.query_api_brief(
        candidate_names
    )

    if not candidate_details:
        api_recommend: list[str] = []
    elif llm is not None:
        try:
            api_recommend = filter_relevant_functions(
                task,
                algorithm,
                candidate_details,
                llm,
            )
        except Exception:
            logger.exception(
                "Failed to filter relevant functions"
            )
            api_recommend = candidate_names
    elif llm_fallback is not None:
        api_recommend = llm_fallback(candidate_details)
    else:
        api_recommend = candidate_names

    valid_names = set(data_loader.get_api_names())

    api_recommend = sorted(
        {
            name
            for name in api_recommend
            if name in valid_names
        }
    )

    api_from_similar_cases = (
        data_loader.extract_apis_from_cases(
            retrieved_samples
        )
    )

    all_apis = sorted(
        set(api_recommend)
        | set(api_from_similar_cases)
    )

    return {
        "complex_types": complex_types,
        "retrieved_candidates": candidate_names,
        "candidate_details": candidate_details,
        "api_recommend": api_recommend,
        "api_from_similar_cases": api_from_similar_cases,
        "apis_for_this_task": all_apis,
        "library_func_recommend": [],
    }
