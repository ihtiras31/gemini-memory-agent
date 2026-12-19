#!/usr/bin/env python3
"""Stdio JSON-RPC 2.0 MCP server exposing Mnemo's persistent cross-chat memory engine."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

_BACKEND_DIR = str(Path(__file__).resolve().parent)
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from config import settings
from database import MemoryDB
from llm_client import GeminiMemoryLLM
from memory_engine import MemoryEngine
from transcript_indexer import TranscriptIndexer

PROTOCOL_VERSION = "2024-11-05"

TOOLS = [
    {
        "name": "remember",
        "description": "Store a durable memory (fact, preference, project, deadline, or study note) into Mnemo's persistent cross-chat knowledge store.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Memory text to persist."},
                "category": {
                    "type": "string",
                    "enum": ["fact", "preference", "project", "deadline", "study"],
                    "default": "fact",
                },
                "entities": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional entities for knowledge graph linking.",
                },
            },
            "required": ["content"],
        },
    },
    {
        "name": "recall",
        "description": "Retrieve relevant memories using Mnemo's hybrid semantic + time-decay + knowledge-graph scoring.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Query to search across memories."},
                "top_k": {"type": "integer", "default": 5, "minimum": 1, "maximum": 20},
            },
            "required": ["query"],
        },
    },
    {
        "name": "list_memories",
        "description": "List stored memories filtered by status ('active', 'superseded', or 'all').",
        "inputSchema": {
            "type": "object",
            "properties": {
                "status": {
                    "type": "string",
                    "enum": ["active", "superseded", "all"],
                    "default": "active",
                }
            },
        },
    },
    {
        "name": "get_memory_graph",
        "description": "Return the nodes and edges of Mnemo's current active knowledge graph.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "sync_past_chats",
        "description": "Index past Antigravity conversation transcripts (~/.gemini/antigravity/brain) into Mnemo's cross-chat memory store.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "brain_dir": {
                    "type": "string",
                    "description": "Optional custom brain directory path.",
                },
                "force": {
                    "type": "boolean",
                    "default": False,
                    "description": "Re-index all transcripts even if unchanged.",
                },
            },
        },
    },
]


class MnemoMCPServer:
    def __init__(self, db_path: str | None = None) -> None:
        self.db = MemoryDB(db_path or settings.db_path)
        self.llm = GeminiMemoryLLM()
        self.engine = MemoryEngine(self.db, self.llm)

    def handle_request(self, req: dict[str, Any]) -> dict[str, Any] | None:
        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        # Notifications have no id and expect no response
        if req_id is None and method.startswith("notifications/"):
            return None

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "mnemo-memory", "version": "1.0.0"},
                },
            }

        if method == "ping":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}

        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}

        if method == "tools/call":
            name = params.get("name")
            args = params.get("arguments") or {}
            try:
                result_data = self._call_tool(name, args)
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [
                            {
                                "type": "text",
                                "text": json.dumps(result_data, ensure_ascii=False, indent=2),
                            }
                        ]
                    },
                }
            except Exception as exc:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "isError": True,
                        "content": [{"type": "text", "text": f"Error: {exc}"}],
                    },
                }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }

    def _call_tool(self, name: str | None, args: dict[str, Any]) -> Any:
        if name == "remember":
            content = str(args.get("content", "")).strip()
            if not content:
                raise ValueError("'content' is required")
            category = str(args.get("category", "fact"))
            entities = args.get("entities") or None
            return self.engine.store_memory(content=content, category=category, entities=entities)

        if name == "recall":
            query = str(args.get("query", "")).strip()
            if not query:
                raise ValueError("'query' is required")
            top_k = int(args.get("top_k", 5))
            return self.engine.retrieve(query=query, top_k=top_k)

        if name == "list_memories":
            status = str(args.get("status", "active"))
            return self.db.list_memories(status=status, include_embedding=False)

        if name == "get_memory_graph":
            return self.engine.get_graph_payload()

        if name == "sync_past_chats":
            indexer = TranscriptIndexer(db=self.db, llm=self.llm)
            return indexer.sync(
                brain_dir=args.get("brain_dir"),
                force=bool(args.get("force", False)),
            )

        raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    server = MnemoMCPServer()
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            req = json.loads(raw)
        except json.JSONDecodeError as exc:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue

        resp = server.handle_request(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
