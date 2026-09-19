from __future__ import annotations

import json
import logging
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
import torch
from rank_bm25 import BM25Okapi
from transformers import AutoModel, AutoTokenizer


LOGGER = logging.getLogger("case_retrieval")


# ============================================================
# 1. Case corpus utilities
# ============================================================

def text_value(value: Any) -> str:
    """
    将 JSON 中任意类型的值转换为字符串。

    与 AutoPLC case_corpus.py 中的 _text 行为保持一致：
    - None -> ""
    - dict/list -> JSON 字符串
    - 其他值 -> str(value)
    """
    if value is None:
        return ""

    if isinstance(value, (dict, list)):
        return json.dumps(
            value,
            ensure_ascii=False,
        )

    return str(value)


def build_case_text(case_json: dict) -> str:
    """
    将一个 ST 案例需求 JSON 转换为检索文本。

    与 AutoPLC 原实现保持一致：
    只索引需求 JSON，不索引完整 ST 源码。
    """

    parts = [
        f"Name: {text_value(case_json.get('name'))}",
        f"Title: {text_value(case_json.get('title'))}",
        f"Description: {text_value(case_json.get('description'))}",
        f"Type: {text_value(case_json.get('type'))}",
    ]

    for field_name, label in [
        ("input", "Input"),
        ("output", "Output"),
        ("in/out", "InOut"),
    ]:
        values = case_json.get(field_name, []) or []

        if not isinstance(values, list):
            values = [values]

        for item in values:
            if isinstance(item, dict):
                parts.append(
                    f"{label}: "
                    f"name={text_value(item.get('name'))}; "
                    f"type={text_value(item.get('type'))}; "
                    f"description={text_value(item.get('description'))}"
                )
            else:
                parts.append(
                    f"{label}: {text_value(item)}"
                )

    return "\n".join(
        part
        for part in parts
        if part.strip()
    )


def tokenize(text: str) -> list[str]:
    """
    将文本切分为 BM25 token。

    与 AutoPLC 原实现保持一致：
    - 英文标识符；
    - 数字；
    - 中文连续片段；
    - 全部转小写。
    """

    return re.findall(
        r"[a-z_][a-z0-9_]*|"
        r"\d+(?:\.\d+)?|"
        r"[\u4e00-\u9fff]+",
        str(text).lower(),
    )


def load_case_documents(
    requirement_dir: str | Path,
) -> list[dict]:
    """
    从 ST 需求 JSON 目录加载案例文档。

    返回：

    [
        {
            "name": "...",
            "text": "...",
            "requirement_path": "..."
        }
    ]
    """

    requirement_dir = Path(requirement_dir)

    if not requirement_dir.exists():
        raise FileNotFoundError(
            f"Requirement directory not found: {requirement_dir}"
        )

    documents: list[dict] = []
    used_names: set[str] = set()

    for path in sorted(requirement_dir.glob("*.json")):
        try:
            with path.open(
                "r",
                encoding="utf-8-sig",
            ) as file:
                case_json = json.load(file)

            name = str(
                case_json.get("name") or path.stem
            ).strip()

            if not name:
                LOGGER.warning(
                    "Skipping case without name: %s",
                    path,
                )
                continue

            if name in used_names:
                LOGGER.warning(
                    "Skipping duplicated case name: %s",
                    name,
                )
                continue

            documents.append(
                {
                    "name": name,
                    "text": build_case_text(case_json),
                    "requirement_path": str(path),
                }
            )

            used_names.add(name)

        except (
            OSError,
            UnicodeError,
            json.JSONDecodeError,
        ) as exc:
            LOGGER.warning(
                "Skipping invalid JSON %s: %s",
                path,
                exc,
            )

    if not documents:
        raise ValueError(
            f"No valid case JSON files found in: {requirement_dir}"
        )

    return documents


# ============================================================
# 2. Embedding model
# ============================================================

class LocalEmbeddingModel:
    """
    使用 Hugging Face Transformers 对文本做向量编码。

    与 AutoPLC embedding_model.py 保持一致：

    1. AutoTokenizer；
    2. AutoModel；
    3. max_length=512；
    4. attention mask mean pooling；
    5. L2 normalize；
    6. 输出 numpy.float32。
    """

    def __init__(
        self,
        model_path: str,
        max_length: int = 512,
    ) -> None:
        self.model_path = model_path
        self.max_length = max_length

        self.device = (
            "cuda"
            if torch.cuda.is_available()
            else "cpu"
        )

        LOGGER.info(
            "Loading embedding model: %s",
            model_path,
        )
        LOGGER.info(
            "Embedding device: %s",
            self.device,
        )

        self.tokenizer = AutoTokenizer.from_pretrained(
            model_path
        )

        self.model = AutoModel.from_pretrained(
            model_path
        )

        self.model.to(self.device)
        self.model.eval()

    @staticmethod
    def mean_pooling(
        model_output,
        attention_mask: torch.Tensor,
    ) -> torch.Tensor:
        """
        对 token hidden states 做 attention-mask mean pooling。
        """

        token_embeddings = model_output.last_hidden_state

        mask = (
            attention_mask
            .unsqueeze(-1)
            .expand(token_embeddings.size())
            .float()
        )

        summed = torch.sum(
            token_embeddings * mask,
            dim=1,
        )

        counted = torch.clamp(
            mask.sum(dim=1),
            min=1e-9,
        )

        return summed / counted

    def encode(
        self,
        texts: list[str],
        batch_size: int = 16,
    ) -> np.ndarray:
        """
        将多段文本转换为二维 numpy 数组。

        返回 shape：

        [文本数量, embedding_dimension]
        """

        if not texts:
            return np.empty(
                (0, 0),
                dtype=np.float32,
            )

        all_embeddings: list[np.ndarray] = []

        for start in range(
            0,
            len(texts),
            batch_size,
        ):
            batch = texts[
                start:start + batch_size
            ]

            encoded = self.tokenizer(
                batch,
                padding=True,
                truncation=True,
                max_length=self.max_length,
                return_tensors="pt",
            )

            encoded = {
                key: value.to(self.device)
                for key, value in encoded.items()
            }

            with torch.no_grad():
                model_output = self.model(
                    **encoded
                )

            pooled = self.mean_pooling(
                model_output,
                encoded["attention_mask"],
            )

            normalized = torch.nn.functional.normalize(
                pooled,
                p=2,
                dim=1,
            )

            batch_embeddings = (
                normalized
                .cpu()
                .numpy()
                .astype(np.float32)
            )

            all_embeddings.append(
                batch_embeddings
            )

            current = min(
                start + batch_size,
                len(texts),
            )

            LOGGER.info(
                "Encoded embeddings: %d/%d",
                current,
                len(texts),
            )

        return np.concatenate(
            all_embeddings,
            axis=0,
        )


# ============================================================
# 3. Reciprocal Rank Fusion
# ============================================================

def reciprocal_rank_fusion(
    ranked_lists: list[list[str]],
    rrf_k: int = 60,
    top_k: int | None = None,
) -> list[str]:
    """
    使用 Reciprocal Rank Fusion 融合多个排序列表。

    AutoPLC 原公式：

        score[name] += 1 / (rrf_k + rank)

    rank 从 1 开始。
    """

    if rrf_k <= 0:
        raise ValueError(
            "rrf_k must be greater than zero"
        )

    scores = defaultdict(float)

    for ranked_list in ranked_lists:
        seen: set[str] = set()

        for rank, name in enumerate(
            ranked_list,
            start=1,
        ):
            if name in seen:
                continue

            seen.add(name)

            scores[name] += 1.0 / (
                rrf_k + rank
            )

    result = sorted(
        scores,
        key=lambda name: scores[name],
        reverse=True,
    )

    if top_k is not None:
        return result[:top_k]

    return result


# ============================================================
# 4. Local ST case retriever
# ============================================================

class LocalCaseRetriever:
    """
    独立版 ST 本地案例检索器。

    检索流程：

        task description
            ↓
        BM25
            ↓
        Vector Search
            ↓
        RRF
            ↓
        Same-task filtering
            ↓
        Fallback alternatives
            ↓
        Load JSON and ST source
    """

    def __init__(
        self,
        index_dir: str | Path,
        requirements_dir: str | Path,
        code_dir: str | Path,
        embedding_model_path: str,
        top_k: int = 3,
        candidate_k: int = 20,
        rrf_k: int = 60,
        embedding_max_length: int = 512,
    ) -> None:
        self.index_dir = Path(index_dir)
        self.requirements_dir = Path(requirements_dir)
        self.code_dir = Path(code_dir)

        self.top_k = int(top_k)
        self.candidate_k = int(candidate_k)
        self.rrf_k = int(rrf_k)

        documents_path = (
            self.index_dir / "documents.json"
        )

        tokens_path = (
            self.index_dir / "bm25_tokens.json"
        )

        embeddings_path = (
            self.index_dir / "embeddings.npy"
        )

        for path in [
            documents_path,
            tokens_path,
            embeddings_path,
        ]:
            if not path.exists():
                raise FileNotFoundError(
                    f"Missing retrieval index file: {path}\n"
                    "Run scripts/build_index.py first."
                )

        with documents_path.open(
            "r",
            encoding="utf-8",
        ) as file:
            self.documents = json.load(file)

        with tokens_path.open(
            "r",
            encoding="utf-8",
        ) as file:
            tokenized_documents = json.load(file)

        self.names = [
            document["name"]
            for document in self.documents
        ]

        self.texts = [
            document.get("text", "")
            for document in self.documents
        ]

        self.embeddings = np.load(
            embeddings_path
        ).astype(np.float32)

        if len(self.names) != len(
            tokenized_documents
        ):
            raise ValueError(
                "documents and BM25 tokens have different lengths"
            )

        if len(self.names) != len(
            self.embeddings
        ):
            raise ValueError(
                "documents and embeddings have different lengths"
            )

        self.bm25 = BM25Okapi(
            tokenized_documents
        )

        self.embedding_model = LocalEmbeddingModel(
            model_path=embedding_model_path,
            max_length=embedding_max_length,
        )

        LOGGER.info(
            "Loaded local ST case index: %d cases",
            len(self.names),
        )

    def search_bm25(
        self,
        query: str,
    ) -> list[str]:
        """
        BM25 检索，返回候选案例名称。
        """

        query_tokens = tokenize(query)

        scores = self.bm25.get_scores(
            query_tokens
        )

        ranked_indices = np.argsort(
            scores
        )[::-1][:self.candidate_k]

        return [
            self.names[int(index)]
            for index in ranked_indices
        ]

    def search_vector(
        self,
        query: str,
    ) -> list[str]:
        """
        向量检索，返回候选案例名称。

        由于 query 和 documents embedding 都已经 L2 normalize，
        点积等价于 cosine similarity。
        """

        query_embedding = self.embedding_model.encode(
            [query],
            batch_size=1,
        )[0]

        scores = np.dot(
            self.embeddings,
            query_embedding,
        )

        ranked_indices = np.argsort(
            scores
        )[::-1][:self.candidate_k]

        return [
            self.names[int(index)]
            for index in ranked_indices
        ]

    @staticmethod
    def is_same_task(
        case_name: str,
        task_name: str,
    ) -> bool:
        """
        判断案例名称和任务名称是否属于同一个任务。

        AutoPLC 原逻辑：

            case_name in task_name
            or task_name in case_name
        """

        case_name = str(
            case_name or ""
        ).lower()

        task_name = str(
            task_name or ""
        ).lower()

        if not case_name or not task_name:
            return False

        return (
            case_name in task_name
            or task_name in case_name
        )

    def search_names(
        self,
        query: str,
        task_name: str = "",
    ) -> dict:
        """
        执行 BM25、向量检索、RRF 和同任务过滤。

        返回诊断信息，便于调试和审计。
        """

        bm25_names = self.search_bm25(
            query
        )

        vector_names = self.search_vector(
            query
        )

        fused_names = reciprocal_rank_fusion(
            ranked_lists=[
                bm25_names,
                vector_names,
            ],
            rrf_k=self.rrf_k,
            top_k=None,
        )

        filtered_names = [
            name
            for name in fused_names
            if not self.is_same_task(
                case_name=name,
                task_name=task_name,
            )
        ]

        LOGGER.info(
            "BM25 candidates: %s",
            bm25_names[:5],
        )

        LOGGER.info(
            "Vector candidates: %s",
            vector_names[:5],
        )

        LOGGER.info(
            "RRF candidates: %s",
            fused_names[:self.top_k],
        )

        LOGGER.info(
            "Filtered candidates: %s",
            filtered_names[:self.top_k],
        )

        return {
            "bm25_candidates": bm25_names,
            "vector_candidates": vector_names,
            "rrf_candidates": fused_names,
            "filtered_candidates": filtered_names,
        }

    def load_requirement(
        self,
        name: str,
    ) -> dict | None:
        """
        加载案例需求 JSON。
        """

        json_path = (
            self.requirements_dir
            / f"{name}.json"
        )

        if not json_path.exists():
            LOGGER.warning(
                "Requirement JSON not found: %s",
                json_path,
            )
            return None

        try:
            with json_path.open(
                "r",
                encoding="utf-8-sig",
            ) as file:
                return json.load(file)
        except (
            OSError,
            UnicodeError,
            json.JSONDecodeError,
        ) as exc:
            LOGGER.warning(
                "Failed to load requirement %s: %s",
                json_path,
                exc,
            )
            return None

    def load_source_code(
        self,
        name: str,
    ) -> str:
        """
        加载案例 ST 源码。

        如果源码不存在，返回空字符串。
        """

        code_path = (
            self.code_dir
            / f"{name}.st"
        )

        if not code_path.exists():
            LOGGER.warning(
                "ST source code not found: %s",
                code_path,
            )
            return ""

        try:
            return code_path.read_text(
                encoding="utf-8"
            )
        except (
            OSError,
            UnicodeError,
        ) as exc:
            LOGGER.warning(
                "Failed to load ST source %s: %s",
                code_path,
                exc,
            )
            return ""

    def load_examples(
        self,
        names: list[str],
    ) -> list[dict]:
        """
        根据名称加载完整案例对象。

        返回结构与 AutoPLC RetrievedExample 对象对应：

        {
            "name": "...",
            "json_desc": {...},
            "code": "..."
        }
        """

        examples: list[dict] = []

        for name in names:
            json_desc = self.load_requirement(
                name
            )

            if json_desc is None:
                continue

            source_code = self.load_source_code(
                name
            )

            examples.append(
                {
                    "name": name,
                    "json_desc": json_desc,
                    "code": source_code,
                }
            )

        return examples

    def retrieve(
        self,
        task: dict,
        alternatives: list[str] | None = None,
    ) -> tuple[list[dict], dict]:
        """
        执行完整案例检索。

        返回：

            examples, metadata
        """

        query = str(
            task.get("description", "")
        )

        task_name = str(
            task.get("name", "")
        )

        if not query.strip():
            raise ValueError(
                "task.description must not be empty"
            )

        search_meta = self.search_names(
            query=query,
            task_name=task_name,
        )

        names = list(
            search_meta["filtered_candidates"][
                :self.top_k
            ]
        )

        fallback_cases_used: list[str] = []

        for alternative in alternatives or []:
            if len(names) >= self.top_k:
                break

            if self.is_same_task(
                case_name=alternative,
                task_name=task_name,
            ):
                continue

            if alternative in names:
                continue

            names.append(alternative)
            fallback_cases_used.append(
                alternative
            )

        names = names[:self.top_k]

        examples = self.load_examples(
            names
        )

        metadata = {
            "query": query,
            "task_name": task_name,
            "bm25_candidates": search_meta[
                "bm25_candidates"
            ],
            "vector_candidates": search_meta[
                "vector_candidates"
            ],
            "rrf_candidates": search_meta[
                "rrf_candidates"
            ],
            "filtered_candidates": search_meta[
                "filtered_candidates"
            ],
            "fallback_cases_used": (
                fallback_cases_used
            ),
            "final_case_names": [
                example["name"]
                for example in examples
            ],
        }

        return examples, metadata


# ============================================================
# 5. Index building
# ============================================================

def build_index(
    requirements_dir: str | Path,
    output_dir: str | Path,
    embedding_model_path: str,
    batch_size: int = 16,
    embedding_max_length: int = 512,
) -> None:
    """
    根据 ST 需求 JSON 构建：

    - documents.json
    - bm25_tokens.json
    - embeddings.npy
    """

    requirements_dir = Path(
        requirements_dir
    )

    output_dir = Path(
        output_dir
    )

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    LOGGER.info(
        "Loading requirements from: %s",
        requirements_dir,
    )

    documents = load_case_documents(
        requirements_dir
    )

    texts = [
        document["text"]
        for document in documents
    ]

    LOGGER.info(
        "Number of cases: %d",
        len(documents),
    )

    embedding_model = LocalEmbeddingModel(
        model_path=embedding_model_path,
        max_length=embedding_max_length,
    )

    embeddings = embedding_model.encode(
        texts,
        batch_size=batch_size,
    )

    tokenized_documents = [
        tokenize(text)
        for text in texts
    ]

    documents_path = (
        output_dir / "documents.json"
    )

    tokens_path = (
        output_dir / "bm25_tokens.json"
    )

    embeddings_path = (
        output_dir / "embeddings.npy"
    )

    with documents_path.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            documents,
            file,
            ensure_ascii=False,
            indent=2,
        )

    with tokens_path.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            tokenized_documents,
            file,
            ensure_ascii=False,
        )

    np.save(
        embeddings_path,
        embeddings,
    )

    LOGGER.info(
        "Finished building index"
    )
    LOGGER.info(
        "Documents: %s",
        documents_path,
    )
    LOGGER.info(
        "BM25 tokens: %s",
        tokens_path,
    )
    LOGGER.info(
        "Embeddings: %s",
        embeddings_path,
    )
