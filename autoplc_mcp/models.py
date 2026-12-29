from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator

# 定义任务所有字段
class Task(BaseModel):
    name: str = ""
    description: str = Field(min_length=1)
    title: str = ""
    type: str = ""
    input: list[Any] = Field(default_factory=list)
    output: list[Any] = Field(default_factory=list)

    model_config = {"extra": "allow"}

# 检查description是否是空字符串，如果是空字符串则报错
    @field_validator("description")
    @classmethod
    def description_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("description must not be blank")
        return value


# 定义检索到的一个案例需要的字段：name、案例需求、代码。
class RetrievedCase(BaseModel):
    name: str
    json_desc: dict[str, Any] = Field(default_factory=dict)
    code: str = ""

# 定义检索返回的结果，案例列表+检索过程信息。
class RetrievalResult(BaseModel):
    cases: list[RetrievedCase]
    metadata: dict[str, Any]

# 推荐的api结果。
class RecommendationResult(BaseModel):
    complex_types: list[str]
    retrieved_candidates: list[str]
    candidate_details: list[dict[str, Any]]
    api_recommend: list[str]
    api_from_similar_cases: list[str]
    apis_for_this_task: list[str]
    library_func_recommend: list[str]
