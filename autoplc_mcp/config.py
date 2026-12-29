from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# 得到autoplc_mcp路径
PACKAGE_ROOT = Path(__file__).resolve().parent
# 得到data路径
DATA_ROOT = PACKAGE_ROOT / "data"
#定义模型路径
DEFAULT_EMBEDDING_MODEL = PACKAGE_ROOT / "models" / "bge-small-en-v1.5"



# 从环境中读入bool值，把字符串转为bool类型。
def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() not in {"0", "false", "no", "off"}


# 定义了autoplc的配置参数。
@dataclass(frozen=True)
class AutoPLCConfig:
    data_root: Path = DATA_ROOT
    embedding_model: str = str(DEFAULT_EMBEDDING_MODEL)
    case_top_k: int = 3
    case_candidate_k: int = 20
    rrf_k: int = 60
    embedding_max_length: int = 512
    api_score_threshold: float = 3.0
    api_top_k: int = 2
    llm_enabled: bool = True


# 从环境变量中读取配置，如果没有则使用默认值。
    @classmethod
    def from_env(cls) -> AutoPLCConfig:
        return cls(
            data_root=Path(os.getenv("AUTOPLC_DATA_ROOT", DATA_ROOT)).resolve(),
            embedding_model=os.getenv("AUTOPLC_EMBEDDING_MODEL",  str(DEFAULT_EMBEDDING_MODEL)),
            case_top_k=int(os.getenv("AUTOPLC_CASE_TOP_K", "3")),
            case_candidate_k=int(os.getenv("AUTOPLC_CASE_CANDIDATE_K", "20")),
            rrf_k=int(os.getenv("AUTOPLC_RRF_K", "60")),
            embedding_max_length=int(os.getenv("AUTOPLC_EMBEDDING_MAX_LENGTH", "512")),
            api_score_threshold=float(os.getenv("AUTOPLC_API_SCORE_THRESHOLD", "3")),
            api_top_k=int(os.getenv("AUTOPLC_API_TOP_K", "2")),
            llm_enabled=_env_bool("AUTOPLC_LLM_ENABLED", True),
        )


# 返回data_root下的cases和api目录。
    @property
    def case_root(self) -> Path:
        return self.data_root / "cases"

    @property
    def api_root(self) -> Path:
        return self.data_root / "api"


    # 检索data_root下的文件是否存在，若不存在则抛出异常
    def validate(self) -> None:
        required = (
            self.case_root / "index" / "documents.json",
            self.case_root / "index" / "bm25_tokens.json",
            self.case_root / "index" / "embeddings.npy",
            self.case_root / "requirements",
            self.case_root / "code",
            self.api_root / "st_brief_keywords.jsonl",
            self.api_root / "st_functions_usage.json",
            self.api_root / "stopwords_english.txt",
        )
        missing = [str(path) for path in required if not path.exists()]
        if missing:
            raise FileNotFoundError("Missing AutoPLC data files:\n" + "\n".join(missing))
