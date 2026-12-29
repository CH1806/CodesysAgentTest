# AutoPLC MCP

Independent stdio MCP server for local Structured Text case retrieval and API recommendation.
It does not import from or read `.fast-agent/skills` at runtime.

## Tools

- `retrieve_similar_cases(task)` — retrieve complete local examples before logic planning.
- `recommend_st_apis(task, retrieved_cases, logic_plan)` — recommend ST APIs after planning.

Start the server from the repository root:

```powershell
uv run python -m autoplc_mcp.server
```

The embedding model is loaded lazily on the first retrieval and cached for the server process.
The default `BAAI/bge-small-en-v1.5` model must be available in the Hugging Face cache or
downloadable on the first retrieval; for air-gapped deployments, pre-cache it or set
`AUTOPLC_EMBEDDING_MODEL` to a local model directory.
API recommendation is deterministic/offline by default. Set `AUTOPLC_LLM_ENABLED=true` plus
`AUTOPLC_LLM_BASE_URL`, `AUTOPLC_LLM_API_KEY`, and `AUTOPLC_LLM_MODEL` to enable optional LLM
filtering. `AUTOPLC_DATA_ROOT` and `AUTOPLC_EMBEDDING_MODEL` override the packaged defaults.
Set `AUTOPLC_API_SCORE_THRESHOLD` to tune the offline BM25 cutoff (default: 3).

Rebuild the bundled case index with:

```powershell
uv run python -m autoplc_mcp.build_index
```