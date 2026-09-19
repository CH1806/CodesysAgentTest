from __future__ import annotations

from typing import Any


def validate_task(task: Any) -> dict[str, Any]:
    if not isinstance(task, dict):
        raise ValueError("task must be a JSON object")

    if not task.get("description") and not task.get("name"):
        raise ValueError(
            "task must contain at least description or name"
        )

    return task


def validate_algorithm(algorithm: Any) -> str:
    if algorithm is None:
        return ""

    if not isinstance(algorithm, str):
        raise ValueError("algorithm must be a string")

    return algorithm


def validate_retrieved_samples(
    samples: Any,
) -> list[str]:
    if samples is None:
        return []

    if not isinstance(samples, list):
        raise ValueError(
            "retrieved_samples must be an array"
        )

    return [
        str(item)
        for item in samples
        if item is not None
    ]


def validate_input_document(
    document: dict[str, Any],
) -> tuple[dict[str, Any], str, list[str]]:
    if not isinstance(document, dict):
        raise ValueError(
            "input document must be a JSON object"
        )

    task = validate_task(document.get("task", {}))

    algorithm = validate_algorithm(
        document.get("algorithm", "")
        or document.get("logic_for_this_task", "")
    )

    samples = validate_retrieved_samples(
        document.get("retrieved_samples", [])
        or document.get("sample_names", [])
    )

    return task, algorithm, samples
