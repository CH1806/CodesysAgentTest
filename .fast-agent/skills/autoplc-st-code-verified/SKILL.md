---
name: autoplc-st-code-verified
description: >
  Use this skill for CODESYS Structured Text / IEC 61131-3 ST tasks, including
    generating, modifying, repairing, optimizing, and verifying PROGRAM,
    FUNCTION_BLOCK, and FUNCTION POUs. Follow the workflow defined in this skill:
    when the user's input lacks information required by the tools in subsequent
    stages, ask the user to supply the missing details, unless the user explicitly
    says to let the agent generate randomly; then normalize the task, retrieve
    similar AutoPLC cases, create a logic plan, recommend ST APIs, and generate
    complete ST code from the collected context. When the user provides a CODESYS
    project or requests project changes or compilation, use the available CODESYS
    tools to write, validate, compile, collect diagnostics, and repair the code as
    appropriate. Clearly distinguish generated example code from code that has been
    compiled or otherwise validated. The detailed execution rules are defined in
    this SKILL.md.

---

# CODESYS ST Generation And Compilation Workflow

Use this skill whenever the user asks to generate, modify, complete, repair, optimize, or verify CODESYS Structured Text, IEC 61131-3 ST, a PROGRAM, a FUNCTION_BLOCK, or a FUNCTION.

If the final answer contains ST code, execute this workflow. Do not generate final ST code directly from the user request without first retrieving similar cases, creating a logic plan, recommending ST APIs, and attempting CODESYS compilation when a project context is available.

## Required Workflow

Execute these stages in order:

0. Check requirement sufficiency before using any generation or retrieval tool. If required details are missing, ask clarifying questions and stop.
1. Preserve and normalize the original requirement.
2. Retrieve similar cases with `autoplc__retrieve_similar_cases`.
3. Produce a logic plan from the original requirement and retrieved cases.
4. Recommend ST APIs with `autoplc__recommend_st_apis`.
5. Generate ST code from all four context sources: original requirement, retrieved cases, logic plan, and API recommendation.
6. Write the code to the target CODESYS project and compile it with CODESYS MCP when the user requested verified code or project modification.
7. If compilation fails, feed the exact compiler diagnostics back into the LLM and repair the complete ST code. Retry compilation up to three total attempts.
8. Return either the compiled code and validation result, a clear three-attempt failure report, or a blocker report that asks for the missing project/tool context.

## Workflow State

Maintain this state throughout the task:

```json
{
  "original_requirement": "The user's unmodified requirement text",
  "task": {},
  "retrieved_cases": [],
  "logic_plan": "",
  "api_recommendation": {},
  "generated_code": "",
  "compile_attempts": [],
  "attempt": 1
}
```

Do not drop earlier context during repair attempts. Every repair attempt must still use the original requirement, retrieved cases, logic plan, API recommendation, current code, and compiler diagnostics.

## Stage 0: Check Requirement Sufficiency

Before retrieval, planning, API recommendation, or code generation, determine whether the request contains enough information to produce meaningful and verifiable ST.

For any request that asks to generate, modify, repair, optimize, or verify production CODESYS ST, the requirement must identify:

- Target CODESYS project path or an already open project context.
- Target POU name and POU type: `PROGRAM`, `FUNCTION_BLOCK`, or `FUNCTION`.
- Input variables, output variables, and any retained/internal state variables that must be used.
- IO mapping or external signal semantics, including active-high or active-low behavior.
- Timing requirements such as cycle assumptions, timers, delays, debounce, watchdogs, scan-rate constraints, or timeout values.
- Operating modes such as automatic, manual, initialization, reset, fault, and maintenance behavior.
- Safety constraints and fail-safe output states.

If any of these details are missing and the user has not explicitly requested a non-compiled example, ask concise clarifying questions and stop. Do not call `autoplc__retrieve_similar_cases`, do not call `autoplc__recommend_st_apis`, and do not output ST code.

If the user explicitly asks for an illustrative example without project validation, you may continue after clearly stating that the result will be uncompiled example code and listing the assumptions that will be used. Even in that case, retrieval and API recommendation remain mandatory before code generation.

Do not invent sensor meanings, IO names, timer values, safety behavior, or POU placement for a production request. Ambiguous requests such as "generate road-light logic" require clarification first.

## Stage 1: Normalize The Requirement

Convert the user request into a task object without changing the user's intent.

Use this shape:

```json
{
  "name": "TASK_OR_POU_NAME",
  "title": "Short human-readable task title",
  "description": "Full original requirement, including constraints and behavior",
  "type": "PROGRAM",
  "input": [
    {
      "name": "InputName",
      "type": "BOOL",
      "description": "Input meaning"
    }
  ],
  "output": [
    {
      "name": "OutputName",
      "type": "BOOL",
      "description": "Output meaning"
    }
  ]
}
```

Rules:

- Preserve the full original requirement in `description`.
- Use `PROGRAM`, `FUNCTION_BLOCK`, or `FUNCTION` according to the user request. If unspecified, choose the smallest reasonable CODESYS POU type and state the assumption.
- Do not delete behavior because variable details are missing. If required production details are missing, return to Stage 0 and ask for them instead of recording assumptions.
- Use the same `task` object for all AutoPLC MCP calls.

## Stage 2: Retrieve Similar Cases

Before planning or code generation, call:

```text
autoplc__retrieve_similar_cases
```

Use this argument shape:

```json
{
  "task": {
    "name": "TASK_OR_POU_NAME",
    "title": "Short human-readable task title",
    "description": "Full original requirement",
    "type": "PROGRAM",
    "input": [],
    "output": []
  }
}
```

Save the result as `retrieved_cases`.

Requirements:

- Similar-case retrieval must happen before logic planning.
- Do not generate code before retrieving cases.
- Treat retrieved cases as references, not final code.
- Identify which case patterns are useful for the current requirement.
- Identify differences between the retrieved cases and the current requirement.
- Do not mechanically copy case code as the final answer.

## Stage 3: Create The Logic Plan

Create `logic_plan` with the Agent LLM after retrieval. The plan must be based on:

1. `original_requirement`
2. `task`
3. `retrieved_cases`
4. IEC 61131-3 and CODESYS ST rules

The plan must cover:

- Inputs, outputs, internal variables, and POU type.
- Safety or priority conditions.
- State or sequence behavior.
- Timers, counters, edge detection, arithmetic, conversions, or library calls needed.
- Initialization and cyclic execution behavior.
- How retrieved cases influence the solution.
- Known assumptions caused by incomplete user input.

Do not ignore the original requirement when retrieved cases are incomplete or mismatched.

## Stage 4: Recommend ST APIs

After `logic_plan` exists, call:

```text
autoplc__recommend_st_apis
```

Use this argument shape:

```json
{
  "task": {
    "name": "TASK_OR_POU_NAME",
    "title": "Short human-readable task title",
    "description": "Full original requirement",
    "type": "PROGRAM",
    "input": [],
    "output": []
  },
  "retrieved_cases": [],
  "logic_plan": "The generated logic plan"
}
```

Save the result as `api_recommendation`.

Extract and consider:

- Standard function blocks.
- Functions and operators.
- Library functions.
- Data types.
- Timer, counter, and edge-detection patterns.
- APIs used by retrieved cases that are suitable for the current task.

If an API recommendation conflicts with compiler feedback, the compiler feedback wins. If it conflicts with the user's requirement, preserve the user's requirement and choose another compilable implementation.

## Stage 5: Generate ST Code

Before generating code, assemble this complete context for the Agent LLM:

```text
## Original User Requirement
{original_requirement}

## Normalized Task
{task}

## Retrieved Similar Cases
{retrieved_cases}

## Logic Plan
{logic_plan}

## ST API Recommendation
{api_recommendation}

## Code Generation Requirement
Generate complete CODESYS Structured Text that satisfies the original requirement.
Declare all variables.
Use valid IEC 61131-3 / CODESYS syntax.
Use APIs, function blocks, and types that are recommended or known to be available.
Return complete code, not pseudocode or fragments.
```

The generated code must:

- Include a complete `PROGRAM`, `FUNCTION_BLOCK`, or `FUNCTION` structure unless the user explicitly provided an existing POU body to patch.
- Declare every variable that is referenced.
- Instantiate timers, counters, triggers, and function blocks before use.
- Avoid undeclared libraries and nonexistent functions.
- Avoid explanatory text inside the ST code block.
- Preserve user-provided POU names, interfaces, and structure when modifying existing code.
- Be suitable for writing into a CODESYS project and compiling.

## Stage 6: Compile With CODESYS MCP

If the user provides enough project context, compile the generated code with CODESYS MCP. Required context normally includes a CODESYS project path and the target POU or object to update.

Use the available CODESYS tools exposed in the current session. Tool names may be prefixed by the MCP server, for example:

```text
codesys__codesys.project.open
codesys__codesys.pou.set_text
codesys__codesys.build.validate
codesys__codesys.build.build
codesys__codesys.build.rebuild
codesys__codesys.build.messages
```

Compilation tool selection:

1. Prefer `codesys.build.validate` if it is available.
2. Otherwise use `codesys.build.build`.
3. Use `codesys.build.rebuild` when a full rebuild is required or requested.
4. After compilation, call `codesys.build.messages` if available to collect diagnostics.
5. Do not treat a missing exception as proof of success. Inspect returned `success`, `failed`, `errors`, `diagnostics`, `messages`, or equivalent fields.

Normalize compile results like this:

```json
{
  "success": false,
  "errors": [
    {
      "message": "Compiler error text",
      "line": 12,
      "column": 5,
      "severity": "error"
    }
  ],
  "warnings": [],
  "raw_result": {}
}
```

If no project path, target POU, write tool, or compile tool is available for a production or verification request, do not generate final ST code. Ask the user to provide the missing project/POU/tool context. Do not claim that retrieval, API recommendation, or validation succeeded if the corresponding tool call was skipped or failed.

If the user explicitly selected illustrative example mode, do not claim the code was compiled. State clearly that AutoPLC retrieval, planning, and API recommendation were completed, and that real CODESYS compilation was not performed because example mode has no project/tool context.

## Stage 7: Repair And Retry Compilation

Allow at most three total generation/repair and compilation attempts.

For each attempt:

1. Generate or repair complete ST code.
2. Write the complete code to the target CODESYS object when project context is available.
3. Compile with the best available CODESYS build tool.
4. Collect detailed compiler diagnostics with `codesys.build.messages` when available.
5. If compilation succeeds, stop and return success.
6. If compilation fails and fewer than three attempts have been used, feed the exact diagnostics back into the Agent LLM and repair the complete code.
7. If the third attempt fails, stop and return a failure report.

Repair prompts must include:

```text
## Original Requirement
{original_requirement}

## Retrieved Similar Cases
{retrieved_cases}

## Logic Plan
{logic_plan}

## ST API Recommendation
{api_recommendation}

## Current ST Code
{generated_code}

## Compile Attempt N Diagnostics
{compile_errors}

## Repair Requirement
Repair the ST code according to the compiler diagnostics.
Do not change the user's intended behavior.
Preserve correct logic from the previous attempt.
Return complete CODESYS ST code, not a patch or fragment.
```

Never retry blindly. The concrete compiler messages must be used as repair input.

## Final Response Format

When compilation succeeds, return:

```markdown
## Result

CODESYS Structured Text was generated and passed CODESYS compilation validation.

- Similar cases retrieved: yes
- Logic plan generated: yes
- ST APIs recommended: yes
- CODESYS compilation: success
- Compile attempts: N
- Errors: 0
- Warnings: X

```iecst
<complete final ST code>
```
```

When compilation cannot be attempted because project or tool context is missing for an explicitly requested illustrative example, return:

```markdown
## Result

Structured Text was generated in explicitly requested illustrative-example mode after AutoPLC similar-case retrieval, logic planning, and ST API recommendation.

CODESYS compilation was not performed because the current request did not provide the required CODESYS project path, target POU, or available compile tool context. This code must still be compiled in CODESYS before use.

```iecst
<complete generated ST code>
```
```

When three attempts fail, include this exact statement:

```text
编译三次都失败了。
```

Then return:

```markdown
## Result

编译三次都失败了。

The code below is the third attempt and did not pass CODESYS compilation.

```iecst
<third-attempt ST code>
```

## Compilation Failure History

### Attempt 1

<errors and diagnostics>

### Attempt 2

<errors and diagnostics>

### Attempt 3

<errors and diagnostics>
```

Do not claim success after three failed attempts.

If AutoPLC retrieval or API recommendation fails, report the exact tool failure and stop. Do not silently continue to code generation. If a CODESYS write, build, or diagnostic tool fails because its required input is unavailable, report the missing input and ask the user for it rather than presenting unverified code.