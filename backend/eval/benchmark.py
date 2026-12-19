#!/usr/bin/env python3
"""Deterministic evaluation benchmark comparing Vector-Only, Vector+Decay, and Mnemo Full Hybrid."""
from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from database import MemoryDB
from llm_client import GeminiMemoryLLM
from memory_engine import MemoryEngine, ScoringWeights


def _build_corpus(db: MemoryDB, llm: GeminiMemoryLLM, engine: MemoryEngine, now: float) -> dict[str, str]:
    s1 = db.create_session("S1: Projeler")
    s2 = db.create_session("S2: Okul & Sınav")
    s3 = db.create_session("S3: Müzik & Günlük")
    s4 = db.create_session("S4: Eski Notlar")

    mem_ids: dict[str, str] = {}

    def add(key: str, text: str, category: str, importance: float, sid: str, age_days: float, entities: list[str]):
        m = engine.store_memory(
            content=text,
            category=category,
            importance=importance,
            source_session_id=sid,
            entities=entities,
            created_at=now - age_days * 86400.0,
        )
        mem_ids[key] = m["id"]

    # Exact project names & distractors
    add("matnot", "Lenovo Android tablette stylus kalem ile ders notu almak için MatNot v5 uygulaması geliştirildi.", "project", 0.90, s1["id"], 2.0, ["MatNot", "Android", "Lenovo"])
    add("lecturenotes", "İlk tuval prototipi LectureNotes Çakma adıyla silgi ve kement araçlarıyla çizildi.", "project", 0.72, s1["id"], 14.0, ["LectureNotes", "Android"])
    add("mnemo", "Mnemo, sohbetten sohbete kalıcı hafıza sağlayan Gemini MCP eklentisidir.", "project", 0.90, s1["id"], 1.0, ["Mnemo", "Gemini"])
    add("spotify_sad", "Spotify açıldı ve hüzünlü şarkı olarak Teoman İstanbul'da Sonbahar çalındı.", "preference", 0.75, s3["id"], 3.0, ["Spotify", "Teoman"])
    add("spotify_rock", "Spotify Türkçe Rock listesinde Adamlar Sarılırım Birine başlatıldı.", "preference", 0.75, s3["id"], 5.0, ["Spotify", "Adamlar"])
    add("old_exam_note", "Diferansiyel denklemler dersine dönem başında temel çalışma notları alındı.", "study", 0.50, s4["id"], 45.0, ["Diferansiyel Denklemler"])
    add("recent_exam_plan", "Diferansiyel denklemler vizesi için üç günlük tekrar ve soru çözüm planı hazırlandı.", "study", 0.88, s2["id"], 1.0, ["Diferansiyel Denklemler", "Sınav"])
    add("pytorch_study", "PyTorch ve NumPy kullanarak yapay zeka modelleri üzerine deneyler yapılıyor.", "study", 0.85, s1["id"], 4.0, ["PyTorch", "NumPy"])
    add("cern_plan", "CERN yaz stajı başvurusu için gelecek yıl GNO ve İngilizce hazırlığı planlanıyor.", "deadline", 0.85, s2["id"], 2.0, ["CERN", "IELTS"])
    add("github_cv", "GitHub CV portfolyosu için doğrulamalı matematik ve hafıza ajanı fikri öne çıktı.", "project", 0.82, s1["id"], 3.0, ["GitHub", "Matematik"])
    add("old_ide_pref", "Eskiden proje düzenlemesi için başka bir editör kullanılıyordu.", "preference", 0.45, s4["id"], 60.0, ["Proje"])
    add("recent_api_pref", "Backend servislerinde FastAPI ve SQLite WAL modu tercih ediliyor.", "preference", 0.85, s1["id"], 2.0, ["FastAPI", "SQLite"])

    # Contradiction pair: old Friday deadline should be superseded by Monday
    engine.consolidate_turn(
        session_id=s2["id"],
        user_msg="Lineer cebir sınavım cuma günü yapılacak.",
        assistant_msg="Not edildi.",
    )
    engine.consolidate_turn(
        session_id=s2["id"],
        user_msg="Lineer cebir sınavım pazartesiye ertelendi.",
        assistant_msg="Güncellendi.",
    )
    active_linear = [m for m in db.list_memories(status="active") if "lineer cebir" in m["content"].lower()]
    if active_linear:
        mem_ids["linear_exam_latest"] = active_linear[0]["id"]

    return mem_ids


def evaluate_config(
    engine: MemoryEngine,
    queries: list[tuple[str, str]],
    weights: ScoringWeights,
    now: float,
) -> dict[str, float]:
    r1 = 0
    r3 = 0
    rr_sum = 0.0
    for q, target_id in queries:
        hits = engine.retrieve(query=q, top_k=5, weights=weights, now_ts=now)
        ids = [h["id"] for h in hits]
        if target_id in ids:
            rank = ids.index(target_id) + 1
            if rank == 1:
                r1 += 1
            if rank <= 3:
                r3 += 1
            rr_sum += 1.0 / rank
    n = max(len(queries), 1)
    return {
        "r1": r1 / n,
        "r3": r3 / n,
        "mrr": rr_sum / n,
    }


def main() -> None:
    now = time.time()
    with tempfile.TemporaryDirectory() as tmp:
        db = MemoryDB(str(Path(tmp) / "bench.db"))
        llm = GeminiMemoryLLM(api_key="")
        engine = MemoryEngine(db=db, llm=llm)
        mem_ids = _build_corpus(db, llm, engine, now)

        queries = [
            ("MatNot yazı uygulaması", mem_ids["matnot"]),
            ("tablet kalem stylus uygulama", mem_ids["matnot"]),
            ("LectureNotes Çakma tuval", mem_ids["lecturenotes"]),
            ("Mnemo MCP eklentisi", mem_ids["mnemo"]),
            ("spotify hüzünlü şarkı Teoman", mem_ids["spotify_sad"]),
            ("spotify Türkçe rock Adamlar", mem_ids["spotify_rock"]),
            ("diferansiyel denklemler güncel çalışma", mem_ids["recent_exam_plan"]),
            ("PyTorch yapay zeka deneyleri", mem_ids["pytorch_study"]),
            ("CERN yaz stajı IELTS", mem_ids["cern_plan"]),
            ("GitHub CV portfolyo fikri", mem_ids["github_cv"]),
            ("FastAPI SQLite tercihi", mem_ids["recent_api_pref"]),
            ("lineer cebir sınavı ne zaman", mem_ids["linear_exam_latest"]),
        ]

        # Contradiction check: old Friday memory must be superseded
        all_linear = [m for m in db.list_memories(status="all") if "lineer cebir" in m["content"].lower()]
        superseded_old = any(m["status"] == "superseded" and "cuma" in m["content"].lower() for m in all_linear)
        active_new = any(m["status"] == "active" and "pazartesi" in m["content"].lower() for m in all_linear)
        conflict_acc = 1.0 if (superseded_old and active_new) else 0.0

        configs = [
            ("Vector-Only (Baseline)", ScoringWeights(alpha=1.0, beta=0.0, gamma=0.0, decay_lambda=0.05, bm25_weight=0.0)),
            ("Vector + Time Decay", ScoringWeights(alpha=0.70, beta=0.30, gamma=0.0, decay_lambda=0.05, bm25_weight=0.0)),
            ("Mnemo Full Hybrid (BM25+Vec+Decay+Graph)", ScoringWeights(alpha=0.55, beta=0.25, gamma=0.20, decay_lambda=0.05, bm25_weight=0.45)),
        ]

        print("| Konfigürasyon | Recall@1 | Recall@3 | MRR | Çelişki Çözümü |")
        print("| :--- | :---: | :---: | :---: | :---: |")
        for name, w in configs:
            m = evaluate_config(engine, queries, w, now)
            print(
                f"| {name} | {m['r1']*100:.1f}% | {m['r3']*100:.1f}% | {m['mrr']:.3f} | {conflict_acc*100:.0f}% |"
            )


if __name__ == "__main__":
    main()
