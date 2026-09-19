---
name: st-planning
description: >-
  Mandatory intermediate planning skill for IEC 61131-3 Structured Text code
  generation. For any request to generate, modify, or complete ST code, first
  run this planning skill, then use the generated planning_result output as the
  basis for ST code generation. This skill generates a natural-language PLC/ST
  algorithm plan directly from the task requirements without retrieving or using
  similar cases. Only skip this skill if the user explicitly says to skip
  planning.
---

# ST Planning Skill

This skill is the mandatory planning stage before IEC 61131-3 Structured Text code generation.

It reproduces the AutoPLC ST planning/modeling stage as a standalone fast-agent skill. It generates a natural-language PLC/ST algorithm plan from a task JSON, optionally using retrieved similar cases and their pre-generated `.plan` files as few-shot examples.

The skill does **not** generate final ST code. It generates the plan that downstream ST code generation must read and follow.

## Mandatory use rule

For any user request that asks to generate, modify, complete, or repair Structured Text / ST / PLC code:

1. Run case retrieval when relevant.
2. Run this `st-planning` skill.
3. Read the generated planning output from this skill.
4. Use that plan as the basis for ST code generation.

Do not skip this skill unless the user explicitly says to skip planning.

Do not claim this skill was used unless `scripts/run.py` actually executed and the generated `planning_result` output was read.

## What this skill does

Given a task JSON, this skill:

1. Loads and validates the task requirements.
2. Builds a PLC/ST planning prompt from the current task only.
3. Calls the configured OpenAI-compatible LLM.
4. Writes one planning output package under `output/<TASK_NAME>/`.


## Installed-path output rule

The output path is fixed by code. Do **not** pass an output path in the terminal.

The runner resolves its installed skill directory from its own file path:

```text
scripts/run.py -> scripts -> st_planning
```

Then it always writes planning outputs to:

```text
<installed_st_planning_skill_dir>/output/<SANITIZED_TASK_NAME>/
```

In the current development checkout, this means:

```text
D:\fast-agent-main\fast-agent-main1111\fast-agent-main\.fast-agent\skills\st_planning\output\<SANITIZED_TASK_NAME>\
```

For the current sample task:

```json
{
  "name": "TEST_RISING_EDGE_COUNTER"
}
```

The output package directory is:

```text
D:\fast-agent-main\fast-agent-main1111\fast-agent-main\.fast-agent\skills\st_planning\output\TEST_RISING_EDGE_COUNTER\
```

`<SANITIZED_TASK_NAME>` is derived from the task JSON `name` field. Normal task names such as `TEST_RISING_EDGE_COUNTER` remain unchanged. Invalid Windows path characters are replaced so the output folder is safe after packaging and installation.

Repeated runs for the same task overwrite the latest files in the same task package folder. This is intentional: `output/<TASK_NAME>/planning_result.txt` always represents the latest plan for that task.

## Required input files

### 1. Task JSON

Default location:

```text
<installed_st_planning_skill_dir>/task.json
```

The runner also accepts `--task` if a caller needs to provide a different task JSON, but this does not affect the output root. The output package still goes under the installed skill directory's `output/<TASK_NAME>/` folder.

Example:

```json
{
  "title": "Example PLC task",
  "name": "EXAMPLE_TASK",
  "description": "Describe the PLC/ST programming requirement here.",
  "type": "FUNCTION_BLOCK",
  "input": [],
  "output": [],
  "in/out": [],
  "return_value": [],
  "status_codes": {},
  "user_defined_types": []
}
```

The minimum required field is:

```json
{
  "name": "EXAMPLE_TASK"
}
```

However, a complete task JSON is strongly recommended.

### 2. Retrieved examples JSON

Default location when the file exists:

```text
<installed_st_planning_skill_dir>/retrieved_examples.json
```

This file usually comes from the previous retrieval skill.

The runner also accepts `--retrieved` if a caller needs to provide a different retrieved examples JSON.

Accepted format:

```json
[
  {
    "name": "ARRAY_TREND",
    "json_desc": {
      "name": "ARRAY_TREND",
      "description": "..."
    }
  }
]
```

Also accepted:

```json
{
  "retrieved_examples": [
    {
      "name": "ARRAY_TREND",
      "json_desc": {
        "name": "ARRAY_TREND",
        "description": "..."
      }
    }
  ]
}
```

Each retrieved example should contain:

- `name`
- `json_desc`

The `name` field is used to find:

```text
references/st_case_plan/oscat_english/<name>.plan
```

## Required reference data

The default case plan directory is:

```text
references/st_case_plan/oscat_english
```

It should contain files such as:

```text
ARRAY_TREND.plan
AUTORUN.plan
IRTRANS_RCV_1.plan
```

These files are migrated from AutoPLC:

```text
data/rag_data/st/st_case_plan/oscat_english
```

## Environment variables

The skill uses an OpenAI-compatible chat completion API.

Set one of:

```text
PLANNING_API_KEY
API_KEY
```

Optionally set one of:

```text
PLANNING_BASE_URL
BASE_URL
```

If `PLANNING_BASE_URL` or `BASE_URL` is not set, the configured/default endpoint is used.

## Run command

Recommended command from the project root or any working directory:

```powershell
python D:\fast-agent-main\fast-agent-main1111\fast-agent-main\.fast-agent\skills\st_planning\scripts\run.py
```

This uses:

```text
<installed_st_planning_skill_dir>/task.json
<installed_st_planning_skill_dir>/retrieved_examples.json
<installed_st_planning_skill_dir>/references/planning_config.json
```

and automatically writes to:

```text
<installed_st_planning_skill_dir>/output/<TASK_NAME>/
```

Example resolved output for the current task:

```text
D:\fast-agent-main\fast-agent-main1111\fast-agent-main\.fast-agent\skills\st_planning\output\TEST_RISING_EDGE_COUNTER\
```

If a caller needs to provide a non-default task or retrieved examples file, use:

```powershell
python D:\fast-agent-main\fast-agent-main1111\fast-agent-main\.fast-agent\skills\st_planning\scripts\run.py `
  --task D:\fast-agent-main\fast-agent-main1111\fast-agent-main\.fast-agent\skills\st_planning\task.json
```

Important: there is intentionally no `--output-dir` argument. The output directory is controlled by code and is always relative to the installed `st_planning` skill directory.

To disable few-shot planning for a run:

```powershell
python D:\fast-agent-main\fast-agent-main1111\fast-agent-main\.fast-agent\skills\st_planning\scripts\run.py `
  --use-few-shots false
```

## Output files

The skill writes one planning package per task.

Package location:

```text
output/<TASK_NAME>/
```

For task name `TEST_RISING_EDGE_COUNTER`:

```text
output/TEST_RISING_EDGE_COUNTER/
├── planning_result.txt
├── planning_result.json
├── planning_meta.json
├── planner_messages.json
└── planner_messages.readable.log
```

Downstream ST code generation agents must read the generated plan from:

```text
output/<TASK_NAME>/planning_result.txt
```

or from the structured JSON:

```text
output/<TASK_NAME>/planning_result.json
```

### `planning_result.txt`

Plain text generated algorithm plan.

### `planning_result.json`

Structured result:

```json
{
  "task_name": "EXAMPLE_TASK",
  "logic_for_this_task": "...",
}
```

### `planning_meta.json`

Metadata including model, loaded plans, and missing plans.

### `planner_messages.json`

The exact messages sent to the LLM.

### `planner_messages.readable.log`

Human-readable version of the prompt messages.

## Configuration

Default config:

```text
references/planning_config.json
```

Important fields:

```json
{
  "model": {
    "name": "gemini-3-flash-preview",
    "max_tokens": 16384,
    "temperature": 0.1,
    "top_p": 0.9
  },
  "planning": {
    "use_few_shots": false,
    "plan_set_name": "oscat_english",
    "case_plan_dir": "references/st_case_plan/oscat_english"
  },
  "output": {
    "plan_text_name": "planning_result.txt",
    "plan_json_name": "planning_result.json",
    "meta_name": "planning_meta.json",
    "messages_name": "planner_messages.json"
  }
}
```

The `output` section controls output file names only. It does not control the output directory. The output directory is fixed in `scripts/run.py` as:

```text
<installed_st_planning_skill_dir>/output/<TASK_NAME>/
```

## Downstream usage rule

Before generating final ST code, downstream agents must locate the planning package for the task and read either:

```text
<installed_st_planning_skill_dir>/output/<TASK_NAME>/planning_result.txt
```

or:

```text
<installed_st_planning_skill_dir>/output/<TASK_NAME>/planning_result.json
```

The final ST implementation should follow this plan unless the user explicitly asks to ignore or revise the plan.
