import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


TASK_REQUIREMENTS_PROMPT_EN = """Here is the input, structured in XML format:
<! -- st programming task requirements to be completed -->
<Task_Requirements>
{task_requirements}
</Task_Requirements>
"""


STATE_MACHINE_PROMPT_EN = """
You are a professional PLC engineer working in a Codesys-based development environment.

Please first determine whether the given requirement is a **process control task** or a **data processing task**.

For **process control tasks**:
    1. Analyze the possible control states involved in the process.
    2. Identify clear and deterministic state transition events or conditions.
    3. Describe the algorithmic workflow and control logic in a structured, human-readable manner. Do not output pseudocode or any form of code!

For **data processing tasks**:
    1. Describe the algorithmic workflow and computational steps. Do not output pseudocode or any form of code!

Important:
- Maintain professional and rigorous language, consistent with PLC programming standards.
- Do not initialize In_Out type parameters.
- No need to consider data type conversion unless explicitly required by the task.
- Initialize Static type variables with caution to avoid deleting important retained data.
- If detecting a rising edge, falling edge, or signal transition, use a retained/static variable to store the previous scan-cycle state and compare it with the current state.
- For real-time control systems, always account for PLC scan cycle execution and ensure that the logic is consistent with real-time execution constraints.
""".strip()


def remove_braces(text: Optional[str]) -> str:
    """
    Equivalent to the relevant part of AutoPLC PromptResultUtil.remove_braces.

    Original behavior:
    - Preserve "{ S7_Optimized_Access := 'TRUE' }"
    - Remove {...} fragments
    - Remove (* ... *) comments
    """
    if text is None:
        return ""

    text = text.replace("{ S7_Optimized_Access := 'TRUE' }", "HELLOWORLD")
    text = re.sub(r"\{.*?\}", "", text)
    text = text.replace("HELLOWORLD", "{ S7_Optimized_Access := 'TRUE' }")

    pattern = re.compile(r"\(\*.*?\*\)", re.DOTALL)
    text = re.sub(pattern, "", text)

    return text


def message_to_file_str(messages: List[Dict[str, str]]) -> str:
    """
    Equivalent to AutoPLC PromptResultUtil.message_to_file_str.
    Useful for readable prompt logs.
    """
    message_str = "*" * 10 + " Message BEGIN " + "*" * 10 + "\n"
    for message in messages:
        role = message["role"]
        content = message["content"]
        message_str += "#" * 10 + f" {role} " + "#" * 10 + "\n"
        message_str += f"{content}\n"
    message_str += "*" * 10 + " Message END " + "*" * 10 + "\n\n\n"
    return message_str


# def load_case_plan(case_name: str, plan_dir: Path) -> Optional[str]:
#     """
#     Load one case plan.

#     Original AutoPLC path rule:
#         data/rag_data/st/st_case_plan/<plan_version>/<CASE_NAME>.plan

#     Migrated skill path rule:
#         references/st_case_plan/oscat_english/<CASE_NAME>.plan
#     """
#     plan_path = plan_dir / f"{case_name}.plan"

#     if not plan_path.exists():
#         return None

#     return plan_path.read_text(encoding="utf-8")


# def load_related_plans(
#     retrieved_examples: List[Dict[str, Any]],
#     plan_dir: Path,
# ) -> Tuple[List[str], List[str], List[str]]:
#     """
#     Given retrieved examples, load their corresponding .plan files.

#     Returns:
#         related_plans:
#             Plan text list aligned with retrieved_examples.
#             If missing, an empty string is inserted, matching original AutoPLC behavior.

#         loaded_plan_names:
#             Case names whose plan files were found.

#         missing_plan_names:
#             Case names whose plan files were missing.
#     """
#     related_plans: List[str] = []
#     loaded_plan_names: List[str] = []
#     missing_plan_names: List[str] = []

#     for example in retrieved_examples:
#         case_name = str(example.get("name", "")).strip()

#         if not case_name:
#             related_plans.append("")
#             missing_plan_names.append("<missing-name>")
#             continue

#         plan_text = load_case_plan(case_name=case_name, plan_dir=plan_dir)

#         if plan_text is None:
#             related_plans.append("")
#             missing_plan_names.append(case_name)
#         else:
#             related_plans.append(plan_text)
#             loaded_plan_names.append(case_name)

#     return related_plans, loaded_plan_names, missing_plan_names


# def load_plan_gen_shots(
#     examples: List[Dict[str, Any]],
#     algorithms: List[str],
# ) -> List[Dict[str, str]]:
#     """
#     Equivalent to AutoPLC Modeler.load_plan_gen_shots.

#     Original logic:
#         for example, algo in zip(examples, algorithms):
#             icl_input = plan_shots_prompt_en.format(
#                 task_requirements=str(example['json_desc'])
#             )
#             icl_output = PromptResultUtil.remove_braces(algo)
#             formatted.append({"role": "user", "content": icl_input})
#             formatted.append({"role": "assistant", "content": icl_output})
#     """
#     formatted: List[Dict[str, str]] = []

#     for example, algo in zip(examples, algorithms):
#         json_desc = example.get("json_desc", example)

#         icl_input = PLAN_SHOTS_PROMPT_EN.format(
#             task_requirements=str(json_desc)
#         )
#         icl_output = remove_braces(algo)

#         formatted.append({"role": "user", "content": icl_input})
#         formatted.append({"role": "assistant", "content": icl_output})

#     return formatted


def build_planning_messages(
    task: Dict[str, Any],
) -> List[Dict[str, str]]:
    """
    Build the planning prompt for the current task only.
    """

    return [
        {
            "role": "system",
            "content": STATE_MACHINE_PROMPT_EN,
        },
        {
            "role": "user",
            "content": TASK_REQUIREMENTS_PROMPT_EN.format(
                task_requirements=str(task)
            ),
        },
    ]



def extract_content(response: Any) -> str:
    """
    Extract assistant text from an OpenAI-compatible response.

    Kept compatible with the original AutoPLC implementation:
    - OpenAI-style: response.choices[0].message.content
    - Dict-style: response["choices"][0]["message"]["content"]
    - Anthropic-style fallback: response.content[0].text
    """
    if response is None:
        return ""

    if hasattr(response, "choices"):
        choice = response.choices[0]

        if hasattr(choice, "message") and hasattr(choice.message, "content"):
            return choice.message.content or ""

        try:
            return choice["message"]["content"] or ""
        except Exception:
            pass

    if isinstance(response, dict):
        try:
            return response["choices"][0]["message"]["content"] or ""
        except Exception:
            pass

    if hasattr(response, "content"):
        try:
            return response.content[0].text or ""
        except Exception:
            pass

    return str(response)


def run_planning(
    task: Dict[str, Any],
    llm_client: Any,
) -> Dict[str, Any]:
    """
    Main standalone planning function.

    Inputs:
        task:
            Current PLC/ST task JSON.

        retrieved_examples:
            Output from retrieval skill.
            Each item should contain at least:
                {
                    "name": "CASE_NAME",
                    "json_desc": {...}
                }

        llm_client:
            Object with .call(messages, task_name, role_name).

        plan_dir:
            Directory containing <CASE_NAME>.plan files.

        use_few_shots:
            Whether to include retrieved case plans as few-shot examples.

    Output:
        Dict containing generated plan and metadata.
    """
    if not isinstance(task, dict):
        raise TypeError("task must be a dict")

    if "name" not in task:
        raise ValueError("task must contain a 'name' field")

    # if retrieved_examples is None:
    #     retrieved_examples = []

    # related_plans, loaded_plan_names, missing_plan_names = load_related_plans(
    #     retrieved_examples=retrieved_examples,
    #     plan_dir=plan_dir,
    # )

    messages = build_planning_messages(task=task)

    response = llm_client.call(
        messages=messages,
        task_name=str(task["name"]),
        role_name="planner",
    )

    plan_text = extract_content(response)

    # retrieved_case_names = [
    #     str(example.get("name", "")).strip()
    #     for example in retrieved_examples
    #     if str(example.get("name", "")).strip()
    # ]

    return {
        "task_name": str(task["name"]),
        "logic_for_this_task": plan_text,
        "messages": messages,
    }


def save_planning_outputs(
    result: Dict[str, Any],
    output_dir: Path,
    output_config: Dict[str, str],
    model_name: str,
) -> None:
    """
    Save planning result files.
    """
    output_dir.mkdir(parents=True, exist_ok=True)

    plan_text_name = output_config.get("plan_text_name", "planning_result.txt")
    plan_json_name = output_config.get("plan_json_name", "planning_result.json")
    meta_name = output_config.get("meta_name", "planning_meta.json")
    messages_name = output_config.get("messages_name", "planner_messages.json")

    plan_text = result.get("logic_for_this_task", "")

    plan_json = {
        "task_name": result.get("task_name"),
        "logic_for_this_task": plan_text,
    }

    meta_json = {
        "task_name": result.get("task_name"),
        "model": model_name,
    }

    messages_json = result.get("messages", [])

    (output_dir / plan_text_name).write_text(
        plan_text,
        encoding="utf-8",
    )

    (output_dir / plan_json_name).write_text(
        json.dumps(plan_json, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    (output_dir / meta_name).write_text(
        json.dumps(meta_json, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    (output_dir / messages_name).write_text(
        json.dumps(messages_json, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    (output_dir / "planner_messages.readable.log").write_text(
        message_to_file_str(messages_json),
        encoding="utf-8",
    )
