from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Any

from autoplc_mcp.api_data import APIDataLoader
from autoplc_mcp.config import AutoPLCConfig
from autoplc_mcp.models import RecommendationResult, RetrievalResult, Task
from autoplc_mcp.recommendation import BM25InstructionRetriever, recommend_apis
from autoplc_mcp.retrieval import LocalCaseRetriever

if TYPE_CHECKING:
    from autoplc_mcp.llm import OpenAICompatibleClient


class AutoPLCService:
    """Own and lazily cache the independent AutoPLC models and data loaders."""

    def __init__(self, config: AutoPLCConfig | None = None) -> None:
        self.config = config or AutoPLCConfig.from_env()
        self.config.validate()
        self._case_retriever: LocalCaseRetriever | None = None
        self._api_loader: APIDataLoader | None = None
        self._api_retriever: BM25InstructionRetriever | None = None
        self._llm: OpenAICompatibleClient | None = None
        self._lock = threading.Lock()

    def _get_case_retriever(self) -> LocalCaseRetriever:
        with self._lock:
            if self._case_retriever is None:
                self._case_retriever = LocalCaseRetriever(
                    index_dir=self.config.case_root / "index",
                    requirements_dir=self.config.case_root / "requirements",
                    code_dir=self.config.case_root / "code",
                    embedding_model_path=self.config.embedding_model,
                    top_k=self.config.case_top_k,
                    candidate_k=self.config.case_candidate_k,
                    rrf_k=self.config.rrf_k,
                    embedding_max_length=self.config.embedding_max_length,
                )
            return self._case_retriever

    def _get_api_components(self) -> tuple[APIDataLoader, BM25InstructionRetriever]:
        with self._lock:
            instruction_path = self.config.api_root / "st_brief_keywords.jsonl"
            if self._api_loader is None:
                self._api_loader = APIDataLoader(
                    instruction_path=instruction_path,
                    function_usage_path=self.config.api_root / "st_functions_usage.json",
                )
            if self._api_retriever is None:
                self._api_retriever = BM25InstructionRetriever(
                    instruction_path=instruction_path,
                    stopwords_path=self.config.api_root / "stopwords_english.txt",
                    score_threshold=self.config.api_score_threshold,
                    top_k=self.config.api_top_k,
                )
            return self._api_loader, self._api_retriever

    def _get_llm(self) -> OpenAICompatibleClient | None:
        with self._lock:
            if self._llm is None:
                from autoplc_mcp.llm import OpenAICompatibleClient, load_llm_config

                llm_config = load_llm_config()
                if not llm_config.enabled:
                    return None

                self._llm = OpenAICompatibleClient(llm_config)
            return self._llm

    def retrieve_similar_cases(self, task: Task) -> RetrievalResult:
        examples, metadata = self._get_case_retriever().retrieve(task.model_dump())
        return RetrievalResult.model_validate({"cases": examples, "metadata": metadata})

    def recommend_st_apis(
        self,
        task: Task,
        retrieved_cases: list[dict[str, Any]],
        logic_plan: str,
    ) -> RecommendationResult:
        case_names = []
        for case in retrieved_cases:
            name = case.get("name")
            if isinstance(name, str) and name:
                case_names.append(name)
        loader, retriever = self._get_api_components()
        result = recommend_apis(
            task=task.model_dump(),
            algorithm=logic_plan,
            retrieved_samples=case_names,
            data_loader=loader,
            retriever=retriever,
            llm=self._get_llm(),
        )
        return RecommendationResult.model_validate(result)
