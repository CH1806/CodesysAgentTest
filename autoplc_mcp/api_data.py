from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# 管理每个ST指令/API的详细信息
# 管理每个案例用过哪些函数。
class APIDataLoader:
    """Load ST instruction metadata and case-to-function mappings."""

    def __init__(
        self,
        instruction_path: str | Path,
        function_usage_path: str | Path,
    ) -> None:
        self.instruction_path = Path(instruction_path)
        self.function_usage_path = Path(function_usage_path)

        self.api_details: dict[str, dict[str, Any]] = {}
        self.functions_usage: dict[str, list[str]] = {}

        self._load_instructions()
        self._load_function_usage()

# 读取`st_brief_keywords.jsonl`，把每行指令的名字读入api_details。
    def _load_instructions(self) -> None:
        with self.instruction_path.open("r", encoding="utf-8") as file:
            for line_number, line in enumerate(file, start=1):
                line = line.strip()
                if not line:
                    continue

                try:
                    data = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"Invalid JSONL in {self.instruction_path} at line {line_number}"
                    ) from exc

                instruction_name = data.get("instruction_name")
                if not instruction_name:
                    continue

                self.api_details[str(instruction_name)] = data

# 读入文件st_functions_usage.json，记录每个案例用了哪些函数
    def _load_function_usage(self) -> None:
        with self.function_usage_path.open("r", encoding="utf-8") as file:
            data = json.load(file)

        if not isinstance(data, dict):
            raise ValueError(f"Expected an object in {self.function_usage_path}")

        self.functions_usage = {
            str(case_name): [
                str(function_name) for function_name in function_names if function_name
            ]
            for case_name, function_names in data.items()
            if isinstance(function_names, list)
        }

# 对api的描述信息做精简。
    def query_api_brief(
        self,
        api_names: list[str],
    ) -> list[dict[str, Any]]:
        """Return only the fields needed by the LLM filtering prompt."""

        result: list[dict[str, Any]] = []

        for api_name in api_names:
            data = self.api_details.get(api_name)
            if data is None:
                continue

            brief = data.get("generated_brief", {})

            result.append(
                {
                    "instruction_name": api_name,
                    "generated_brief": {
                        "functional_summary": brief.get(
                            "functional_summary",
                            "",
                        ),
                        "usage_context": brief.get(
                            "usage_context",
                            "",
                        ),
                    },
                    "generated_keywords": data.get(
                        "generated_keywords",
                        [],
                    ),
                }
            )

        return result

# 从相似案例中提取他们用的api。
    def extract_apis_from_cases(
        self,
        case_names: list[str],
    ) -> list[str]:
        """Extract unique APIs used by the supplied similar cases."""

        extracted: set[str] = set()

        for case_name in case_names:
            extracted.update(self.functions_usage.get(case_name, []))

        return sorted(extracted)

    def get_api_names(self) -> list[str]:
        return list(self.api_details.keys())
