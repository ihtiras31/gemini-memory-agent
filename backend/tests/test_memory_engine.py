from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from database import MemoryDB
from llm_client import GeminiMemoryLLM
from main import create_app
from memory_engine import MemoryEngine, ScoringWeights
from transcript_indexer import TranscriptIndexer


@pytest.fixture()
def isolated_engine(tmp_path: Path):
    db_file = str(tmp_path / "test_mnemo.db")
    db = MemoryDB(db_file)
    llm = GeminiMemoryLLM(api_key="")  # Deterministic Demo Mode
    engine = MemoryEngine(db=db, llm=llm)
    return db, llm, engine


def test_exponential_time_decay_math():
    assert MemoryEngine.time_decay(0.0, 0.05) == pytest.approx(1.0)
    d1 = MemoryEngine.time_decay(5.0, 0.05)
    d2 = MemoryEngine.time_decay(20.0, 0.05)
    assert d1 == pytest.approx(math.exp(-0.25))
    assert d2 < d1 < 1.0
    # Higher lambda decays faster
    assert MemoryEngine.time_decay(10.0, 0.2) < MemoryEngine.time_decay(10.0, 0.05)


def test_cross_chat_memory_retrieval_and_exact_score(isolated_engine):
    db, _, engine = isolated_engine
    s1 = db.create_session("Sohbet 1: Tanışma")
    s2 = db.create_session("Sohbet 2: Planlama")

    engine.store_memory(
        content="PyTorch ile yapay zeka ve diferansiyel denklemler üzerine çalışıyorum.",
        category="study",
        importance=0.9,
        source_session_id=s1["id"],
        entities=["PyTorch", "Yapay Zeka", "Diferansiyel Denklemler"],
        triples=[
            {"source": "Kullanıcı", "relation": "çalışıyor", "target": "PyTorch"},
            {"source": "Kullanıcı", "relation": "okuyor", "target": "Diferansiyel Denklemler"},
        ],
    )

    weights = ScoringWeights(alpha=0.55, beta=0.25, gamma=0.20, decay_lambda=0.05)
    results = engine.retrieve(
        query="PyTorch ve diferansiyel denklemler için çalışma planı",
        current_session_id=s2["id"],
        top_k=5,
        weights=weights,
    )

    assert len(results) == 1
    hit = results[0]
    assert hit["is_cross_session"] is True
    assert hit["source_session_id"] == s1["id"]
    assert hit["source_session_title"] == "Sohbet 1: Tanışma"
    expected_total = (
        weights.alpha * hit["semantic_score"]
        + weights.beta * hit["decay_score"]
        + weights.gamma * hit["graph_boost"]
    )
    assert hit["total_score"] == pytest.approx(expected_total, abs=1e-3)


def test_contradiction_resolution_supersedes_old_memory(isolated_engine):
    db, _, engine = isolated_engine
    s1 = db.create_session("Sohbet 1")
    s2 = db.create_session("Sohbet 2")

    engine.consolidate_turn(
        session_id=s1["id"],
        user_msg="Diferansiyel denklemler sınavım cuma günü yapılacak.",
        assistant_msg="Not edildi.",
    )
    active_before = db.list_memories(status="active")
    assert len(active_before) == 1
    old_id = active_before[0]["id"]

    events = engine.consolidate_turn(
        session_id=s2["id"],
        user_msg="Diferansiyel denklemler sınavım pazartesiye ertelendi.",
        assistant_msg="Güncelledim.",
    )

    assert any(ev["action"] == "CONFLICT_RESOLVED" for ev in events)
    old_mem = db.get_memory(old_id)
    assert old_mem is not None
    assert old_mem["status"] == "superseded"
    assert old_mem["superseded_by"] is not None

    active_after = db.list_memories(status="active")
    assert len(active_after) == 1
    assert "pazartesi" in active_after[0]["content"].lower()


def test_fastapi_cross_session_end_to_end(tmp_path: Path):
    app = create_app(db_path=str(tmp_path / "e2e.db"), api_key="")
    client = TestClient(app)

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["mode"] == "demo"

    # Session 1: teach facts
    s1_resp = client.post("/api/sessions", json={"title": "İlk Sohbet"})
    assert s1_resp.status_code == 200
    s1_id = s1_resp.json()["id"]

    chat1 = client.post(
        f"/api/sessions/{s1_id}/chat",
        json={"message": "Ben matematik öğrencisiyim, PyTorch ile yapay zeka projesi geliştiriyorum ve sınavım cuma günü."},
    )
    assert chat1.status_code == 200
    assert len(chat1.json()["events"]) >= 1

    # Session 2: brand new chat should recall Session 1
    s2_resp = client.post("/api/sessions", json={"title": "Yeni Sohbet 2"})
    assert s2_resp.status_code == 200
    s2_id = s2_resp.json()["id"]

    chat2 = client.post(
        f"/api/sessions/{s2_id}/chat",
        json={"message": "Önceki sohbette bahsettiğim sınav ve PyTorch projesi için çalışma planı çıkar."},
    )
    assert chat2.status_code == 200
    body2 = chat2.json()
    recalled = body2["recalled"]
    assert len(recalled) >= 1
    assert any(item["is_cross_session"] for item in recalled)

    graph_resp = client.get("/api/graph")
    assert graph_resp.status_code == 200
    graph = graph_resp.json()
    assert len(graph["nodes"]) >= 2
    assert len(graph["edges"]) >= 1


def test_transcript_indexer_sync_and_idempotency(tmp_path: Path):
    brain = tmp_path / "brain"
    conv_log_dir = brain / "conv-spotify-123" / ".system_generated" / "logs"
    conv_log_dir.mkdir(parents=True)

    rows = [
        {
            "type": "USER_INPUT",
            "created_at": "2026-12-10T12:00:00Z",
            "content": "<USER_REQUEST>\nSpotify'dan hüzünlü bir Türkçe şarkı aç.\n</USER_REQUEST>\n<ADDITIONAL_METADATA>ignored</ADDITIONAL_METADATA>",
        },
        {
            "type": "PLANNER_RESPONSE",
            "created_at": "2026-12-10T12:00:05Z",
            "content": "Spotify açıldı ve Teoman - İstanbul'da Sonbahar çalıyor.",
        },
    ]
    (conv_log_dir / "transcript.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
        encoding="utf-8",
    )

    db = MemoryDB(str(tmp_path / "idx.db"))
    llm = GeminiMemoryLLM(api_key="")
    engine = MemoryEngine(db=db, llm=llm)
    indexer = TranscriptIndexer(db=db, llm=llm)

    first = indexer.sync(brain_dir=brain)
    assert first["conversations_scanned"] == 1
    assert first["conversations_indexed"] == 1
    assert first["memories_added"] == 1

    # Second sync with unchanged mtime should skip
    second = indexer.sync(brain_dir=brain)
    assert second["conversations_indexed"] == 0
    assert second["skipped_unchanged"] == 1

    hits = engine.retrieve("spotify şarkı aç", top_k=3)
    assert len(hits) == 1
    assert "Teoman" in hits[0]["content"]
    assert "Spotify" in hits[0]["entities"]


def test_transcript_cleaner_strips_voice_preamble_and_noise_entities(tmp_path: Path):
    brain = tmp_path / "brain"
    conv_log_dir = brain / "conv-voice-456" / ".system_generated" / "logs"
    conv_log_dir.mkdir(parents=True)

    raw_user = (
        "<USER_REQUEST>\n"
        "With , a live voice handles casual chat, sends tasks here, and speaks your reply. "
        "Without it, reply in markdown. 1. Share one persona with the voice: continue from its last line "
        "with no filler, restatements, or mentions of the voice or instructions, correcting\n"
        '[2026-12-11T09:33:33-08:00] talker: "MatNot v5 için token hesabı yapıyorum."\n'
        '[2026-12-11T09:33:40-08:00] user: "MatNot uygulamasını geliştirmeye devam edelim."\n'
        "</USER_REQUEST>"
    )
    rows = [
        {"type": "USER_INPUT", "created_at": "2026-12-11T09:33:40Z", "content": raw_user},
        {
            "type": "PLANNER_RESPONSE",
            "created_at": "2026-12-11T09:33:45Z",
            "content": "Tabii, MatNot v5 projesi üzerinde çalışmaya devam ediyoruz.",
        },
    ]
    (conv_log_dir / "transcript.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
        encoding="utf-8",
    )

    db = MemoryDB(str(tmp_path / "voice.db"))
    llm = GeminiMemoryLLM(api_key="")
    indexer = TranscriptIndexer(db=db, llm=llm)
    indexer.sync(brain_dir=brain)

    mems = db.list_memories(status="active")
    assert len(mems) == 1
    content = mems[0]["content"]
    assert "live voice handles" not in content.lower()
    assert "share one persona" not in content.lower()
    assert "MatNot" in content

    ents = set(mems[0]["entities"])
    assert "MatNot" in ents
    for noise in ("Kullanıcı", "Asistan", "With", "Without", "Share", "Tabii"):
        assert noise not in ents


def test_bm25_hybrid_boosts_exact_project_name(isolated_engine):
    db, _, engine = isolated_engine
    s1 = db.create_session("Projeler")

    m_distractor = engine.store_memory(
        content="Yazı yazma ve metin düzenleme için genel bir web uygulaması planlandı.",
        category="project",
        importance=0.80,
        source_session_id=s1["id"],
        entities=["Proje"],
    )
    m_target = engine.store_memory(
        content="Lenovo tablette stylus kalem ile not tutulan MatNot yazı yazma uygulaması geliştirildi.",
        category="project",
        importance=0.80,
        source_session_id=s1["id"],
        entities=["MatNot", "Lenovo"],
    )

    hits = engine.retrieve("MatNot yazı yazma uygulaması", top_k=2)
    assert len(hits) == 2
    assert hits[0]["id"] == m_target["id"]
    assert hits[0]["bm25_score"] > hits[1]["bm25_score"]
    assert hits[0]["id"] != m_distractor["id"]
