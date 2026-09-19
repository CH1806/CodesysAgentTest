---
name: autoplc-st-generator
description: >
  Generate CODESYS Structured Text/ST code through the complete AutoPLC workflow.
  Use this skill by default for any user request to generate, modify, complete,
  plan, improve, or repair IEC 61131-3 Structured Text code. This skill retrieves
  similar cases, generates a logic plan, recommends ST APIs, and generates final
  ST code from the requirement, retrieved cases, logic plan, and recommended APIs.
---

# AutoPLC ST Generator

Use this skill whenever the user asks for CODESYS Structured Text/ST code generation.

Do not call the old individual skills directly. This skill is the single entry point.

## Workflow

Always run the pipeline script:

```powershell
python D:\fast-agent-main\fast-agent-main1111\fast-agent-main\.fast-agent\skills\autoplc-st-generator\scripts\run_pipeline.py --input <task_json>
```

The pipeline performs:

1. Similar case retrieval.
2. Logic planning.
3. API recommendation.
4. Final ST code generation using all context.

## Input

The input JSON may be either a direct task object:

```json
{
  "name": "RISING_EDGE_COUNTER",
  "title": "Rising Edge Counter",
  "description": "Create a CODESYS ST function block that counts rising edges of a BOOL input.",
  "type": "FUNCTION_BLOCK",
  "input": [],
  "output": [],
  "in/out": []
}
```

or wrapped as:

```json
{
  "task": {
    "name": "RISING_EDGE_COUNTER",
    "description": "..."
  }
}
```

If the user provides natural language only, first convert it into a task JSON with at least:

```json
{
  "name": "TASK_NAME",
  "description": "Detailed requirement"
}
```

## Output

The pipeline writes:

```text
output/<TASK_NAME>/retrieved_examples.json
output/<TASK_NAME>/retrieval_meta.json
output/<TASK_NAME>/planning_result.json
output/<TASK_NAME>/api_recommendation.json
output/<TASK_NAME>/generation_prompt.json
output/<TASK_NAME>/generated_code.st
output/<TASK_NAME>/pipeline_result.json
```

Read and return the final ST code from:

```text
output/<TASK_NAME>/generated_code.st
```

Also use `pipeline_result.json` when the user asks for details about retrieved cases, planning, or recommended APIs.

## Rules

- Always run this skill before producing final ST code.
- Do not fabricate retrieved case names.
- Retrieved cases must come from `retrieved_examples.json`.
- The final code must be generated from the user requirement, retrieved cases, logic plan, and recommended APIs.
- CODESYS MCP tools are only for project operations, compiling, building, or writing code into a live CODESYS project.