from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from openai import OpenAI


# autoplc-st-generator 
SKILL_DIR = Path(__file__).resolve().parents[1] 

# skills
SKILLS_DIR = SKILL_DIR.parent

WORK_DIR = SKILL_DIR / "work"
OUTPUT_ROOT = SKILL_DIR / "output"

CASE_RETRIEVAL_DIR = SKILLS_DIR / "case_retrieval"
API_RECOMMENDATION_DIR = SKILLS_DIR / "st-api-recommendation"

if str(SKILLS_DIR) not in sys.path:
    sys.path.insert(0, str(SKILLS_DIR))

from shared_llm_config import load_fast_agent_llm_config


PLANNING_SYSTEM_PROMPT = """You are a professional PLC engineer working in a CODESYS-based development environment.

Create a structured natural-language logic plan for the given IEC 61131-3 Structured Text task.

Use the retrieved similar cases as reference material, but do not copy blindly.
Do not output ST code in this planning step.

For process control tasks:
1. Identify control states.
2. Identify deterministic transition conditions.
3. Describe scan-cycle-safe control logic.
4. Include reset, alarm, interlock, timing, and fault handling when relevant.

For data processing tasks:
1. Describe computational steps.
2. Describe variable usage.
3. Describe edge cases.

Important:
- Use PLC/CODESYS terminology.
- Account for PLC scan-cycle execution.
- For rising/falling edge detection, use retained/static previous-cycle variables.
- Do not initialize VAR_IN_OUT parameters.
"""


FINAL_GENERATION_SYSTEM_PROMPT = """You are a senior CODESYS Structured Text engineer.

Generate complete IEC 61131-3 Structured Text code from the supplied requirement, retrieved cases, logic plan, and recommended APIs.

Rules:
- Output only the final ST code.
- Do not include Markdown fences.
- Do not include explanation outside the code.
- Prefer clear CODESYS-compatible syntax.
- Use the recommended APIs when they are relevant.
- Do not invent unavailable library calls when simple ST logic is better.
- Preserve the requested POU type when supplied.
- Include VAR_INPUT, VAR_OUTPUT, VAR_IN_OUT, and internal VAR sections as needed.
- For edge detection, store previous scan-cycle state in an internal variable.
- Make the code complete enough to paste into CODESYS.
"""



# 命令行啊输入参数 输入.json,输出.json,api推荐是否关闭LLM过滤。
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the complete AutoPLC ST generation pipeline."
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Path to task JSON. Accepts either a task object or {'task': {...}}.",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Optional output directory. Defaults to <skill>/output/<TASK_NAME>.",
    )
    parser.add_argument(
        "--offline-api-recommendation",
        action="store_true",
        help="Run API recommendation without LLM filtering.",
    )
    return parser.parse_args()


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8-sig") as file:
        return json.load(file)


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        json.dump(value, file, ensure_ascii=False, indent=2)


def sanitize_task_name(task_name: str) -> str:
    safe_name = re.sub(r'[<>:"/\\|?*\x00-\x1F]+', "_", task_name.strip())
    safe_name = re.sub(r"\s+", "_", safe_name)
    safe_name = safe_name.strip(" ._")
    if not safe_name:
        raise ValueError("task.name must not be empty")
    return safe_name


# 检查输入的task.json是否包含name和description，没有则返回错误
def normalize_task(document: Any) -> dict[str, Any]:
    if not isinstance(document, dict):
        raise ValueError("Input JSON must be an object")

    task = document.get("task", document)
    if not isinstance(task, dict):
        raise ValueError("Input task must be an object")

    name = task.get("name")
    description = task.get("description")

    if not isinstance(name, str) or not name.strip():
        raise ValueError("task.name must be a non-empty string")

    if not isinstance(description, str) or not description.strip():
        raise ValueError("task.description must be a non-empty string")

    return task



# 执行终端命令。
def run_command(command: list[str], cwd: Path) -> None:
    completed = subprocess.run(
        command,
        cwd=str(cwd),
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )

    if completed.returncode != 0:
        message = [
            f"Command failed with exit code {completed.returncode}",
            "Command:",
            " ".join(command),
            "STDOUT:",
            completed.stdout,
            "STDERR:",
            completed.stderr,
        ]
        raise RuntimeError("\n".join(message))


# 传入输入路径和输出路径。
def run_retrieval(task_path: Path, output_dir: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    retrieval_output_dir = output_dir / "retrieval"
    retrieval_output_dir.mkdir(parents=True, exist_ok=True)

    # 执行validate_inputs.py和run.py脚本，传入task.json和retrieval_config.yaml
    run_command(
        [
            sys.executable,
            str(CASE_RETRIEVAL_DIR / "scripts" / "validate_inputs.py"),
            "--task",
            str(task_path),
            "--config",
            str(CASE_RETRIEVAL_DIR / "references" / "retrieval_config.yaml"),
        ],
        cwd=CASE_RETRIEVAL_DIR,
    )

    run_command(
        [
            sys.executable,
            str(CASE_RETRIEVAL_DIR / "scripts" / "run.py"),
            "--task",
            str(task_path),
            "--output-dir",
            str(retrieval_output_dir),
            "--config",
            str(CASE_RETRIEVAL_DIR / "references" / "retrieval_config.yaml"),
        ],
        cwd=CASE_RETRIEVAL_DIR,
    )

    examples = read_json(retrieval_output_dir / "retrieved_examples.json")
    metadata = read_json(retrieval_output_dir / "retrieval_meta.json")


# 这里多写了一份。
    write_json(output_dir / "retrieved_examples.json", examples)
    write_json(output_dir / "retrieval_meta.json", metadata)

    return examples, metadata


# 对检索到的案例进行压缩，保留name,requirement,code字段，code超过5000字符则截断。
def compact_case(case: dict[str, Any]) -> dict[str, Any]:
    code = str(case.get("code", ""))
    if len(code) > 5000:
        code = code[:5000] + "\n(* truncated *)"

    return {
        "name": case.get("name"),
        "requirement": case.get("json_desc"),
        "code": code,
    }


、
# 从fast-agent.yaml中读取大模型配置，调用大模型并返回结果。
def call_llm(messages: list[dict[str, str]], *, max_tokens: int, temperature: float) -> str:
    llm_config = load_fast_agent_llm_config(start_path=Path(__file__))

    client = OpenAI(
        api_key=llm_config.api_key,
        base_url=llm_config.base_url,
    )

    response = client.chat.completions.create(
        model=llm_config.model,
        messages=messages,
        max_tokens=max_tokens,
        temperature=temperature,
        top_p=0.9,
    )

    content = response.choices[0].message.content
    return content or ""


def run_planning(task: dict[str, Any], retrieved_examples: list[dict[str, Any]]) -> dict[str, Any]:
    # 对相似案例进行压缩。
    # compact_examples = [compact_case(item) for item in retrieved_examples]

    # 把任务和检索到的相似案例拼接到messages中。
    messages = [
        {
            "role": "system",
            "content": PLANNING_SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": (
                "Create a PLC/ST logic plan for this task.\n\n"
                "<task>\n"
                f"{json.dumps(task, ensure_ascii=False, indent=2)}\n"
                "</task>\n\n"
                # "<retrieved_similar_cases>\n"
                # f"{json.dumps(compact_examples, ensure_ascii=False, indent=2)}\n"
                # "</retrieved_similar_cases>"
            ),
        },
    ]

    plan_text = call_llm(messages, max_tokens=8192, temperature=0.1)

    return {
        "task_name": task["name"],
        "logic_for_this_task": plan_text,
        "messages": messages,
    }


def run_api_recommendation(
    task: dict[str, Any],
    planning_result: dict[str, Any],
    retrieved_examples: list[dict[str, Any]],
    output_dir: Path,
    offline: bool,
) -> dict[str, Any]:

# 取出相似案例的案例名。
    sample_names = [
        str(item.get("name"))
        for item in retrieved_examples
        if item.get("name")
    ]

    api_input = {
        "task": task,
        "algorithm": planning_result.get("logic_for_this_task", ""),
        "retrieved_samples": sample_names,
    }

    api_input_path = output_dir / "api_recommendation_input.json"
    api_output_path = output_dir / "api_recommendation.json"

    write_json(api_input_path, api_input)

    command = [
        sys.executable,
        str(API_RECOMMENDATION_DIR / "scripts" / "run.py"),
        "--input",
        str(api_input_path),
        "--output",
        str(api_output_path),
        "--config",
        str(API_RECOMMENDATION_DIR / "references" / "api_config.json"),
    ]

    if offline:
        command.append("--offline")

    run_command(command, cwd=API_RECOMMENDATION_DIR)

    return read_json(api_output_path)


def main() -> int:
    args = parse_args()

    input_path = Path(args.input).resolve()
    document = read_json(input_path)
    task = normalize_task(document)

    safe_task_name = sanitize_task_name(str(task["name"]))
    output_dir = (
        Path(args.output_dir).resolve()
        if args.output_dir
        else (OUTPUT_ROOT / safe_task_name).resolve()
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    WORK_DIR.mkdir(parents=True, exist_ok=True)

    task_path = output_dir / "task.json"
    write_json(task_path, task)

    retrieved_examples, retrieval_meta = run_retrieval(task_path, output_dir)

    planning_result = run_planning(task, retrieved_examples)
    write_json(output_dir / "planning_result.json", planning_result)
    (output_dir / "planning_result.txt").write_text(
        planning_result.get("logic_for_this_task", ""),
        encoding="utf-8",
    )

    api_recommendation = run_api_recommendation(
        task=task,
        planning_result=planning_result,
        retrieved_examples=retrieved_examples,
        output_dir=output_dir,
        offline=args.offline_api_recommendation,
    )

    generated_code = run_final_generation(
        task=task,
        retrieved_examples=retrieved_examples,
        planning_result=planning_result,
        api_recommendation=api_recommendation,
        output_dir=output_dir,
    )

    pipeline_result = {
        "ok": True,
        "task": task,
        "output_dir": str(output_dir),
        "retrieved_case_names": [
            item.get("name")
            for item in retrieved_examples
            if item.get("name")
        ],
        "retrieval_meta": retrieval_meta,
        "planning_result": planning_result,
        "api_recommendation": api_recommendation,
        "generated_code_path": str(output_dir / "generated_code.st"),
        "generated_code": generated_code,
    }

    write_json(output_dir / "pipeline_result.json", pipeline_result)

    print(
        json.dumps(
            {
                "ok": True,
                "output_dir": str(output_dir),
                "generated_code_path": str(output_dir / "generated_code.st"),
                "pipeline_result_path": str(output_dir / "pipeline_result.json"),
                "retrieved_case_names": pipeline_result["retrieved_case_names"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
