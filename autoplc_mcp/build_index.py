from __future__ import annotations

import argparse

from autoplc_mcp.config import AutoPLCConfig
from autoplc_mcp.retrieval import build_index


def main() -> None:
    config = AutoPLCConfig.from_env()
    parser = argparse.ArgumentParser(description="Rebuild the standalone AutoPLC case index")
    parser.add_argument("--embedding-model", default=config.embedding_model)
    parser.add_argument("--batch-size", type=int, default=16)
    args = parser.parse_args()
    build_index(
        requirements_dir=config.case_root / "requirements",
        output_dir=config.case_root / "index",
        embedding_model_path=args.embedding_model,
        batch_size=args.batch_size,
        embedding_max_length=config.embedding_max_length,
    )


if __name__ == "__main__":
    main()
