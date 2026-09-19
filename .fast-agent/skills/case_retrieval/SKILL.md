---
name: autoplc-case-retriever
description: >-
  Retrieve real similar AutoPLC ST/PLC cases from a local RAG case library.
  Use this skill before ST generation when similar historical cases are useful, or when the user asks for AutoPLC-style retrieval. Skip it when the user asks for a direct implementation without retrieval.
  Use for PLC/ST tasks, CODESYS ST generation, AutoPLC examples, motor control logic, sequence control, PID control, safety interlocks, fault handling, and similar industrial automation programs.
  A complete request should normally include task name, description, POU type, input variables and types, output variables and types, and key behavior details such as alarms, safety interlocks, mode logic, timing, reset behavior, and hardware constraints.
  If required details are missing, ask the user for them unless the user initially asks the Agent to decide/infer, or says after a follow-up question that anything is acceptable, you decide, use common practice, or similar.
  In those cases, infer reasonable retrieval and draft-code assumptions, clearly state the assumptions, then run the real retrieval workflow.
  Do not claim this skill was used unless work/task.json was prepared, scripts/validate_inputs.py and scripts/run.py were run successfully, and output/retrieved_examples.json was read.
  Do not fabricate retrieved case names; reported case names must come from output/retrieved_examples.json.
---

# AutoPLC ST Case Retrieval Skill

## Purpose

Retrieve similar Structured Text, ST, PLC cases from a local AutoPLC RAG case library.

Given a task JSON, it:

1. builds a query from `task.description`;
2. runs BM25 keyword retrieval;
3. runs Transformer embedding retrieval;
4. fuses rankings with RRF;
5. filters same-task cases;
6. adds fallback cases;
7. loads matched requirement JSON and ST source code.

Output: reference cases for downstream ST planning or code generation.

## When to use

Use when the user:

- asks for similar ST/PLC cases or AutoPLC examples;
- provides a PLC/ST task and wants reference cases;
- wants to generate ST code using retrieved examples;
- asks to inspect, validate, or rebuild the local ST case index.

Do NOT use for:

- general conversation;
- non-ST/non-PLC tasks;
- direct CODESYS project or device operations;
- repository maintenance (format, lint, typecheck).

## Required input

Create one task JSON with at least:

```json
{
  "name": "TASK_NAME",
  "description": "Task requirement text"
}
```

Recommended full format:

```json
{
  "name": "TASK_NAME",
  "title": "Task title",
  "description": "Detailed task requirement",
  "type": "FUNCTION_BLOCK",
  "input": [],
  "output": [],
  "in/out": []
}
```

Required info before running retrieval:

- `name`
- `description`
- POU type (PROGRAM / FUNCTION_BLOCK / FUNCTION)
- input / output variables and their types
- key behavior details (alarms, safety, mode logic)

If any of these are missing, follow the STRICT RULES in the description.

When the user gives a natural-language scenario, convert it to task JSON first.

## Workspace

Skill root:

```text
.fast-agent/skills/case_retrieval
```

Runtime paths (do NOT write to repository root):

```text
work/task.json                  ← temporary task file
output/retrieved_examples.json  ← main output
output/retrieval_meta.json      ← diagnostics
```

Create `work/` and `output/` if missing.

Do NOT delete `work/` or `output/` automatically.

## Execution protocol

### Step 1: Prepare task JSON

Write the task JSON to `work/task.json`. Overwrite for new requests.

### Step 2: Validate

```powershell
python scripts/validate_inputs.py `
  --task work\task.json `
  --config references\retrieval_config.yaml
```

Or with `uv`:

```powershell
uv run python scripts\validate_inputs.py `
  --task work\task.json `
  --config references\retrieval_config.yaml
```

If validation fails, stop and report what is missing.

### Step 3: Run retrieval

```powershell
python scripts/run.py `
  --task work\task.json `
  --output-dir output `
  --config references\retrieval_config.yaml
```

Or with `uv`:

```powershell
uv run python scripts\run.py `
  --task work\task.json `
  --output-dir output `
  --config references\retrieval_config.yaml
```

### Step 4: Read results

Read:

```text
output/retrieved_examples.json
```

Read `output/retrieval_meta.json` only for debugging, ranking questions, or when fewer cases than expected are returned.

### Step 5: Report

Report to the user:

- retrieved case names;
- number of cases;
- output directory;
- whether each case has both requirement JSON and ST source code;
- any warnings.

## Optional: inspect index

Run only when needed (first use, suspicious results, user asks):

```powershell
python scripts/inspect_index.py `
  --config references\retrieval_config.yaml
```

Index is valid when these exist and have matching counts:

```text
rag_data/st/case_index/documents.json
rag_data/st/case_index/bm25_tokens.json
rag_data/st/case_index/embeddings.npy
```

## Optional: rebuild index

Rebuild ONLY when:

- index files are missing;
- index counts do not match;
- RAG case data changed;
- embedding model changed;
- user explicitly asks.

```powershell
python scripts/build_index.py `
  --requirements-dir rag_data/st/st_case_requirement `
  --output-dir rag_data/st/case_index `
  --embedding-model BAAI/bge-small-en-v1.5 `
  --batch-size 16 `
  --max-length 512
```

Same embedding model must be used for index building and query-time retrieval.

## Execution boundaries

Allowed scripts:

```text
scripts/validate_inputs.py
scripts/run.py
scripts/inspect_index.py
```

Allowed only when necessary:

```text
scripts/build_index.py
```

Do NOT run:

```text
uv run scripts/format.py --check
uv run scripts/format.py
uv run scripts/lint.py
uv run scripts/typecheck.py
```

These are for fast-agent source-code development, not retrieval.

Writing to `work/` and `output/` is normal runtime behavior and does not require format, lint, or typecheck.

## Success criteria

1. `validate_inputs.py` finishes without error;
2. `run.py` finishes without error;
3. `output/retrieved_examples.json` exists;
4. `output/retrieval_meta.json` exists;
5. `retrieved_examples.json` contains at least one case;
6. each case contains `name`, `json_desc`, `code`.

## Failure handling

- Validation fails → stop, report missing file/directory/field.
- Fewer cases than expected → read `retrieval_meta.json`, check skipped cases, report.
- Embedding model load fails → report error and configured model; do not change model unless asked.
- Index missing/inconsistent → run `inspect_index.py`, then ask user before rebuilding.

## References

Not loaded automatically. Read only when needed:

- `references/algorithm_notes.md` — how ranking works
- `references/data_dependencies.md` — index files and RAG data layout
- `references/original_autoplc_mapping.md` — fidelity to AutoPLC
- `input_schema.md` — task input format
- `output_schema.md` — output file format