---
name: mnemo
description: "Use when the user invokes /mnemo or asks to remember, recall, sync, or inspect past conversations across Antigravity, Gemini CLI, or Claude Code."
---

# /mnemo — Cross-Chat Persistent Memory

Mnemo gives your coding and chat agent persistent memory across sessions using hybrid semantic similarity, exponential time-decay, and a NetworkX knowledge graph.

## Commands

- `/mnemo sync` — Index all past Antigravity conversations (`~/.gemini/antigravity/brain`) into Mnemo.
- `/mnemo recall "<question>"` — Search across all past sessions for relevant facts, preferences, tools, or decisions.
- `/mnemo remember "<fact>"` — Persist a new durable memory or preference.
- `/mnemo list` — List stored memories (`active`, `superseded`, or `all`).
- `/mnemo graph` — Inspect the knowledge graph nodes and edges.

## How to Execute

Prefer the `mnemo-memory` MCP tools (`sync_past_chats`, `recall`, `remember`, `list_memories`, `get_memory_graph`) whenever connected.

If the MCP server is not yet active in the current session, use the installed Mnemo CLI directly:

```bash
MNEMO_DIR="__MNEMO_DIR__"
"$MNEMO_DIR/backend/.venv/bin/python" "$MNEMO_DIR/backend/cli.py" sync
"$MNEMO_DIR/backend/.venv/bin/python" "$MNEMO_DIR/backend/cli.py" recall "<question>"
"$MNEMO_DIR/backend/.venv/bin/python" "$MNEMO_DIR/backend/cli.py" remember "<fact>"
```

## Response Guidelines

- When answering a recall query, cite the source conversation title (`source_session_title`) and be honest if no matching memory exists — never fabricate past sessions.
- If `recall` returns nothing for a topic that may have happened in an unsynced session, run `sync_past_chats` (or `cli.py sync`) first and re-run `recall`.
