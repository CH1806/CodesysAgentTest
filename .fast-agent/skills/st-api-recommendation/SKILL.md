---
name: st-api-recommendation
description: >
  Recommend CODESYS Structured Text instructions for a PLC task.
  Use this skill when a task already has a natural-language requirement
  and optionally a planning/control-logic result, and the caller needs
  a minimal list of ST instructions for code generation.
---

# ST API Recommendation Skill

## Purpose

This skill independently recommends CODESYS Structured Text instructions.

It does not import `autoplc` or `common`, and it does not generate ST code.
It performs:

1. Complex-type extraction using an OpenAI-compatible LLM.
2. BM25 retrieval over local ST instruction metadata.
3. Candidate filtering using an OpenAI-compatible LLM.
4. API extraction from retrieved similar cases.
5. Deduplication and output of the final API list.

## Input

The runner accepts a JSON object with this shape:

```json
{
  "task": {
    "name": "FIFO",
    "description": "..."
  },
  "algorithm": "...",
  "retrieved_samples": [
    "FIFO"
  ]
}
```

`algorithm` may also be supplied as `logic_for_this_task`. `retrieved_samples` may also be supplied as `sample_names`.

## Output

The output is a JSON object containing:

- `complex_types`
- `retrieved_candidates`
- `candidate_details`
- `api_recommend`
- `api_from_similar_cases`
- `apis_for_this_task`
- `library_func_recommend`

The main field consumed by downstream ST generation is:

```json
{
  "apis_for_this_task": []
}
```

## Run

Offline mode, without LLM calls:

```powershell
python scripts/run.py `
  --input example_input.json `
  --output example_output.json `
  --offline
```

LLM mode:

In normal fast-agent usage, do not set ST_API_BASE_URL/ST_API_KEY/ST_API_MODEL manually.
The runner syncs model/base_url/api_key from .fast-agent/fast-agent.yaml and .fast-agent/fast-agent.secrets.yaml into references/api_config.json before LLM mode runs.

python scripts/run.py `
  --input example_input.json `
  --output example_output.json
```

## Configuration

The default configuration is:

```text
references/api_config.json
```

The following environment variables override the file configuration:

- `ST_API_BASE_URL`
- `ST_API_KEY`
- `ST_API_MODEL`
- `ST_API_TEMPERATURE`
- `ST_API_TOP_P`
- `ST_API_MAX_TOKENS`
- `ST_API_TIMEOUT`

For compatibility, `BASE_URL` and `API_KEY` are also accepted.

## Missing data behavior

- Missing `retrieved_samples` produces an empty `api_from_similar_cases` list.
- Missing or empty planning text does not stop BM25 retrieval.
- If LLM mode fails during complex-type extraction, the skill continues with an empty complex-type list.
- If LLM filtering fails, the skill returns BM25 candidates.
- Unknown API names from the LLM are discarded.
- The final API list is deduplicated and sorted.

## Dependencies

The skill uses the existing project dependencies:

- `openai`
- `jieba`
- `rank_bm25`

It does not depend on AutoPLC Python packages.