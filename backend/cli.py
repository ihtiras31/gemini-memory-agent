#!/usr/bin/env python3
"""Mnemo CLI: sync past Antigravity/Gemini conversations, recall memories, remember facts, or check status."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_BACKEND_DIR = str(Path(__file__).resolve().parent)
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from config import settings
from database import MemoryDB
from llm_client import GeminiMemoryLLM
from memory_engine import MemoryEngine
from transcript_indexer import TranscriptIndexer


def main() -> int:
    parser = argparse.ArgumentParser(prog="mnemo", description="Mnemo Cross-Chat Memory CLI")
    parser.add_argument("--db", default=settings.db_path, help="SQLite database path")
    sub = parser.add_subparsers(dest="command", required=True)

    p_sync = sub.add_parser("sync", help="Index past Antigravity conversations into Mnemo")
    p_sync.add_argument("--brain-dir", default=None, help="Path to Antigravity brain directory")
    p_sync.add_argument("--force", action="store_true", help="Re-index all transcripts")

    p_recall = sub.add_parser("recall", help="Query Mnemo memory across all indexed chats")
    p_recall.add_argument("query", help="Search query")
    p_recall.add_argument("--top-k", type=int, default=5, help="Max results")
    p_recall.add_argument("--json", action="store_true", help="Print JSON output")

    p_rem = sub.add_parser("remember", help="Store a new persistent memory")
    p_rem.add_argument("content", help="Fact or note to remember")
    p_rem.add_argument("--category", default="fact", choices=["fact", "preference", "project", "deadline", "study"])

    sub.add_parser("status", help="Show Mnemo memory stats")

    args = parser.parse_args()
    db = MemoryDB(args.db)
    llm = GeminiMemoryLLM()
    engine = MemoryEngine(db=db, llm=llm)

    if args.command == "sync":
        indexer = TranscriptIndexer(db=db, llm=llm)
        stats = indexer.sync(brain_dir=args.brain_dir, force=args.force)
        print(json.dumps(stats, ensure_ascii=False, indent=2))
        return 0

    if args.command == "recall":
        results = engine.retrieve(query=args.query, top_k=args.top_k)
        if args.json:
            print(json.dumps(results, ensure_ascii=False, indent=2))
            return 0
        if not results:
            print("Eşleşen anı bulunamadı.")
            return 0
        for i, item in enumerate(results, 1):
            print(
                f"[{i}] skor={item['total_score']:.3f} "
                f"(sem={item['semantic_score']:.2f}, decay={item['decay_score']:.2f}, graph={item['graph_boost']:.2f}) "
                f"| {item['source_session_title']}"
            )
            print(f"    {item['content']}")
        return 0

    if args.command == "remember":
        mem = engine.store_memory(content=args.content, category=args.category)
        print(json.dumps({"id": mem["id"], "content": mem["content"], "entities": mem["entities"]}, ensure_ascii=False))
        return 0

    if args.command == "status":
        print(
            json.dumps(
                {
                    "db_path": args.db,
                    "mode": "live" if llm.is_live else "demo",
                    "active_memories": len(db.list_memories(status="active")),
                    "superseded_memories": len(db.list_memories(status="superseded")),
                    "sessions": len(db.list_sessions()),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
