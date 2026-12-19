from __future__ import annotations

import sys
from pathlib import Path

_BACKEND_DIR = str(Path(__file__).resolve().parent)
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from typing import Any
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from config import settings
from database import MemoryDB
from llm_client import GeminiMemoryLLM
from memory_engine import MemoryEngine, ScoringWeights
from transcript_indexer import TranscriptIndexer


class ApiKeyRequest(BaseModel):
    api_key: str = ""
    persist: bool = True


class SessionCreateRequest(BaseModel):
    title: str = "Yeni Sohbet"


class WeightsPayload(BaseModel):
    alpha: float = Field(default=0.55, ge=0.0, le=2.0)
    beta: float = Field(default=0.25, ge=0.0, le=2.0)
    gamma: float = Field(default=0.20, ge=0.0, le=2.0)
    decay_lambda: float = Field(default=0.05, ge=0.0, le=1.0)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)
    weights: WeightsPayload | None = None


class MemorySearchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    top_k: int = Field(default=8, ge=1, le=30)
    session_id: str | None = None
    weights: WeightsPayload | None = None


def create_app(db_path: str | None = None, api_key: str | None = None) -> FastAPI:
    app = FastAPI(title="Mnemo — Gemini Cross-Chat Memory Agent", version="1.0.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:5180",
            "http://127.0.0.1:5180",
        ],
        allow_origin_regex=r"^http://(localhost|127\.0\.0\.1):\d+$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    db = MemoryDB(db_path or settings.db_path)
    llm = GeminiMemoryLLM(api_key=api_key)
    engine = MemoryEngine(db=db, llm=llm)

    app.state.db = db
    app.state.llm = llm
    app.state.engine = engine

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "mode": "live" if llm.is_live else "demo",
            "chat_model": settings.chat_model,
            "embed_model": settings.embed_model,
            "last_error": llm.last_error,
            "active_memories": len(db.list_memories(status="active")),
            "sessions_count": len(db.list_sessions()),
        }

    @app.post("/api/settings/api-key")
    def update_api_key(payload: ApiKeyRequest) -> dict[str, Any]:
        clean_key = payload.api_key.strip()
        llm.set_api_key(clean_key)
        if payload.persist:
            settings.persist_api_key(clean_key)
        return {
            "mode": "live" if llm.is_live else "demo",
            "has_key": bool(clean_key),
        }

    @app.get("/api/sessions")
    def list_sessions() -> list[dict[str, Any]]:
        return db.list_sessions()

    @app.post("/api/sessions")
    def create_session(payload: SessionCreateRequest | None = None) -> dict[str, Any]:
        title = payload.title if payload else "Yeni Sohbet"
        return db.create_session(title=title)

    @app.delete("/api/sessions/{session_id}")
    def delete_session(session_id: str) -> dict[str, Any]:
        deleted = db.delete_session(session_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Session not found")
        return {"deleted": True, "session_id": session_id}

    @app.get("/api/sessions/{session_id}/messages")
    def get_session_messages(session_id: str) -> dict[str, Any]:
        session = db.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        return {
            "session": session,
            "messages": db.list_messages(session_id),
        }

    @app.post("/api/sessions/{session_id}/chat")
    def chat(session_id: str, payload: ChatRequest) -> dict[str, Any]:
        session = db.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")

        user_msg = payload.message.strip()
        if not user_msg:
            raise HTTPException(status_code=400, detail="Message cannot be empty")

        history = db.list_messages(session_id)
        weights = (
            ScoringWeights(
                alpha=payload.weights.alpha,
                beta=payload.weights.beta,
                gamma=payload.weights.gamma,
                decay_lambda=payload.weights.decay_lambda,
            )
            if payload.weights
            else ScoringWeights(
                alpha=settings.alpha,
                beta=settings.beta,
                gamma=settings.gamma,
                decay_lambda=settings.decay_lambda,
            )
        )

        recalled = engine.retrieve(
            query=user_msg,
            current_session_id=session_id,
            top_k=payload.top_k,
            weights=weights,
        )
        other_sessions = [
            s for s in db.list_sessions()
            if s["id"] != session_id and s.get("summary")
        ][:5]

        reply_text = llm.generate_reply(
            session_messages=history,
            recalled_memories=recalled,
            session_summaries=other_sessions,
            user_message=user_msg,
        )

        user_record = db.add_message(session_id=session_id, role="user", content=user_msg)
        assistant_record = db.add_message(
            session_id=session_id,
            role="assistant",
            content=reply_text,
            recalled=recalled,
        )

        events_created = engine.consolidate_turn(
            session_id=session_id,
            user_msg=user_msg,
            assistant_msg=reply_text,
        )
        updated_session = db.get_session(session_id)

        return {
            "session": updated_session,
            "user_message": user_record,
            "assistant_message": assistant_record,
            "recalled": recalled,
            "events": events_created,
            "mode": "live" if llm.is_live else "demo",
        }

    @app.get("/api/memories")
    def list_memories(status: str = "all") -> list[dict[str, Any]]:
        return db.list_memories(status=status, include_embedding=False)

    @app.post("/api/memories/search")
    def search_memories(payload: MemorySearchRequest) -> dict[str, Any]:
        w = (
            ScoringWeights(
                alpha=payload.weights.alpha,
                beta=payload.weights.beta,
                gamma=payload.weights.gamma,
                decay_lambda=payload.weights.decay_lambda,
            )
            if payload.weights
            else ScoringWeights()
        )
        results = engine.retrieve(
            query=payload.query,
            current_session_id=payload.session_id,
            top_k=payload.top_k,
            weights=w,
        )
        return {"query": payload.query, "results": results}

    @app.delete("/api/memories/{memory_id}")
    def delete_memory(memory_id: str) -> dict[str, Any]:
        mem = db.get_memory(memory_id)
        if not mem:
            raise HTTPException(status_code=404, detail="Memory not found")
        db.delete_memory(memory_id)
        db.log_event(action="DELETE", memory_id=memory_id, detail=f"Anı silindi: {mem['content']}")
        return {"deleted": True, "memory_id": memory_id}

    @app.get("/api/graph")
    def get_graph() -> dict[str, Any]:
        return engine.get_graph_payload()

    @app.get("/api/events")
    def get_events(limit: int = 100) -> list[dict[str, Any]]:
        return db.list_events(limit=limit)

    @app.post("/api/sync/antigravity")
    def sync_antigravity(force: bool = False) -> dict[str, Any]:
        indexer = TranscriptIndexer(db=db, llm=llm)
        return indexer.sync(force=force)

    return app


app = create_app()
