from __future__ import annotations

import logging
import sys
from typing import Any

from fastmcp import Context, FastMCP

from autoplc_mcp.models import (  # noqa: TC001 - FastMCP resolves annotations at runtime
    RecommendationResult,
    RetrievalResult,
    Task,
)
from autoplc_mcp.service import AutoPLCService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stderr,
)

mcp = FastMCP(
    name="autoplc",
    instructions=(
        "Retrieve similar PLC Structured Text cases before planning, then recommend ST APIs "
        "after a logic plan has been produced. Call retrieve_similar_cases first and pass its "
        "cases plus the plan to recommend_st_apis."
    ),
)
_service: AutoPLCService | None = None


def get_service() -> AutoPLCService:
    global _service
    if _service is None:
        _service = AutoPLCService()
    return _service


@mcp.tool()
def retrieve_similar_cases(task: Task) -> RetrievalResult:
    """Retrieve independent local AutoPLC examples relevant to an ST generation task."""

    return get_service().retrieve_similar_cases(task)


@mcp.tool()
def recommend_st_apis(
    ctx: Context,
    task: Task,
    retrieved_cases: list[dict[str, Any]],
    logic_plan: str,
) -> RecommendationResult:
    """Recommend ST instructions after retrieval and logic planning."""

    return get_service().recommend_st_apis(task, retrieved_cases, logic_plan)



def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
