# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository layout

- Primary code lives in `wlanggraph/`.
- `wlanggraph/agent.py` builds and compiles the LangGraph graph, and exports the compiled `agent` object.
- `wlanggraph/utils/state.py` defines the graph state, the system prompt, the LLM node, and the conditional routing logic.
- `wlanggraph/utils/nodes.py` implements the tool execution node that converts tool outputs into `ToolMessage`s.
- `wlanggraph/utils/tool.py` loads the local `.env`, defines the available filesystem tools, and initializes the chat model with those tools bound.
- `wlanggraph/langgraph.json` declares the LangGraph entrypoint (`./agent.py:agent`) and the env file path.

## Developer commands

All commands below assume the repository root as the working directory.

### Install dependencies

```bash
python -m pip install -r wlanggraph/requirements.txt
```

### Run the demo entrypoint

```bash
python wlanggraph/agent.py
```

`wlanggraph/agent.py` contains a hardcoded demo prompt in `__main__` that triggers real filesystem writes outside the repository using a Windows path. Treat this as a side-effecting local demo, not a safe smoke test.

### Environment

`wlanggraph/utils/tool.py` auto-loads `wlanggraph/.env` at import time and also respects equivalent exported shell variables:

```bash
OPENAI_API_KEY=...
OPENAI_MODEL=gpt-5.4
```

`OPENAI_MODEL` is optional; `wlanggraph/utils/tool.py` defaults it to `gpt-5.4`.

## Architecture

This repository is a minimal LangGraph agent that loops between an LLM node and a tool node:

1. `wlanggraph/agent.py` creates a `StateGraph(MessagesState)`.
2. The graph starts at `llm_call`.
3. `llm_call` in `wlanggraph/utils/state.py` invokes the chat model with the fixed system prompt plus the accumulated conversation messages.
4. `should_continue` inspects the last AI message for tool calls.
5. If tool calls are present, execution moves to `tool_node` in `wlanggraph/utils/nodes.py`.
6. `tool_node` resolves each tool call through `tools_by_name`, executes the tool, and appends the observation back into state as a `ToolMessage`.
7. The graph loops back to `llm_call` until the model stops requesting tools, then exits.

## Tooling behavior

- The available tools are local filesystem side-effect tools:
  - `make_directory(path)`
  - `write_file(directory, filename, content)`
- `write_file` overwrites existing files.
- The filesystem tools accept arbitrary paths and do not sandbox writes.
- The system prompt in `wlanggraph/utils/state.py` explicitly steers the agent toward writing files outside the project directory, so prompt or tool changes directly affect where side effects happen.
- `wlanggraph/agent.py` includes an import fallback so the graph can be used both as a package import and via direct script execution.

## Validation status

- No repository-local lint, type-check, or test configuration was found.
- No single-test command is currently available because there are no tests in the repository.
- No existing `README.md`, `.cursorrules`, `.cursor/rules/`, or `.github/copilot-instructions.md` were found.
