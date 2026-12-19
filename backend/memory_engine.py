from __future__ import annotations

import math
import time
from collections import Counter
from dataclasses import dataclass
from typing import Any

import networkx as nx
import numpy as np

from database import MemoryDB
from llm_client import GeminiMemoryLLM, _normalize_text, _tokenize


def _bm25_terms(text: str) -> list[str]:
    """Tokenize with light 5-char prefix stems for Turkish agglutinative morphology."""
    tokens = _tokenize(text)
    terms: list[str] = []
    for tok in tokens:
        terms.append(tok)
        if len(tok) >= 5:
            terms.append(f"s:{tok[:5]}")
    return terms


def compute_bm25_scores(
    query: str,
    documents: list[str],
    k1: float = 1.5,
    b: float = 0.75,
) -> list[float]:
    """Stdlib Okapi BM25 normalized to [0.0, 1.0] per query."""
    if not documents:
        return []
    q_terms = _bm25_terms(query)
    if not q_terms:
        return [0.0] * len(documents)

    doc_tokens = [_bm25_terms(d) for d in documents]
    doc_lens = [len(dt) for dt in doc_tokens]
    avgdl = sum(doc_lens) / max(len(doc_lens), 1) or 1.0
    n_docs = len(documents)

    df: Counter[str] = Counter()
    tf_list: list[Counter[str]] = []
    for dt in doc_tokens:
        c = Counter(dt)
        tf_list.append(c)
        for term in c:
            df[term] += 1

    raw_scores: list[float] = []
    unique_q = list(dict.fromkeys(q_terms))
    for i, tf in enumerate(tf_list):
        dl = doc_lens[i]
        score = 0.0
        for term in unique_q:
            freq = tf.get(term, 0)
            if freq == 0:
                continue
            doc_freq = df.get(term, 0)
            idf = math.log(1.0 + (n_docs - doc_freq + 0.5) / (doc_freq + 0.5))
            denom = freq + k1 * (1.0 - b + b * dl / avgdl)
            score += idf * (freq * (k1 + 1.0)) / denom
        raw_scores.append(score)

    max_score = max(raw_scores) if raw_scores else 0.0
    if max_score <= 1e-9:
        return [0.0] * len(documents)
    return [s / max_score for s in raw_scores]


@dataclass
class ScoringWeights:
    alpha: float = 0.55
    beta: float = 0.25
    gamma: float = 0.20
    decay_lambda: float = 0.05
    bm25_weight: float = 0.45


class MemoryEngine:
    """Hybrid semantic + exponential decay + knowledge-graph memory engine."""

    def __init__(self, db: MemoryDB, llm: GeminiMemoryLLM) -> None:
        self.db = db
        self.llm = llm

    @staticmethod
    def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
        if a.size == 0 or b.size == 0 or a.shape != b.shape:
            return 0.0
        denom = float(np.linalg.norm(a) * np.linalg.norm(b))
        if denom < 1e-8:
            return 0.0
        return float(np.dot(a, b) / denom)

    @staticmethod
    def time_decay(age_days: float, decay_lambda: float) -> float:
        return math.exp(-max(0.0, decay_lambda) * max(0.0, age_days))

    def build_graph(self) -> nx.Graph:
        graph = nx.Graph()
        edges = self.db.list_active_graph_edges()
        for e in edges:
            src = e["source"]
            tgt = e["target"]
            graph.add_node(src)
            graph.add_node(tgt)
            graph.add_edge(src, tgt, relation=e["relation"], weight=e["weight"], memory_id=e["memory_id"])
        return graph

    @staticmethod
    def compute_graph_boost(query_text: str, memory_entities: list[str], graph: nx.Graph) -> float:
        if not memory_entities:
            return 0.0

        norm_query = _normalize_text(query_text)
        query_tokens = set(_tokenize(query_text))
        if not query_tokens and not norm_query:
            return 0.0

        # Find seed nodes mentioned in the query
        matched_graph_nodes: set[str] = set()
        for node in graph.nodes:
            norm_node = _normalize_text(str(node))
            node_tokens = set(_tokenize(str(node)))
            if (len(norm_node) >= 3 and norm_node in norm_query) or (node_tokens and node_tokens & query_tokens):
                matched_graph_nodes.add(str(node))

        # Also check direct overlap between query and memory entities even if not in edges yet
        direct_hits = 0
        neighbor_hits = 0
        centrality_map = nx.degree_centrality(graph) if graph.number_of_nodes() > 1 else {}
        max_centrality = 0.0

        for ent in memory_entities:
            ent_str = str(ent)
            norm_ent = _normalize_text(ent_str)
            ent_tokens = set(_tokenize(ent_str))
            is_direct = (len(norm_ent) >= 3 and norm_ent in norm_query) or bool(ent_tokens & query_tokens)
            if is_direct:
                direct_hits += 1
            elif ent_str in graph:
                neighbors = {str(n) for n in graph.neighbors(ent_str)}
                if neighbors & matched_graph_nodes:
                    neighbor_hits += 1
            if ent_str in centrality_map:
                max_centrality = max(max_centrality, float(centrality_map[ent_str]))

        if direct_hits == 0 and neighbor_hits == 0:
            return 0.0

        raw_boost = min(1.0, direct_hits * 0.55 + neighbor_hits * 0.30 + max_centrality * 0.25)
        return float(max(0.0, min(1.0, raw_boost)))

    def retrieve(
        self,
        query: str,
        current_session_id: str | None = None,
        top_k: int = 5,
        weights: ScoringWeights | None = None,
        now_ts: float | None = None,
    ) -> list[dict[str, Any]]:
        w = weights or ScoringWeights()
        now = now_ts if now_ts is not None else time.time()
        memories = self.db.list_memories(status="active", include_embedding=True)
        if not memories:
            return []

        q_vec = self.llm.embed(query)
        graph = self.build_graph()
        bm25_scores = (
            compute_bm25_scores(query, [m["content"] for m in memories])
            if w.bm25_weight > 0.0
            else [0.0] * len(memories)
        )
        scored: list[dict[str, Any]] = []

        for mem, bm25_score in zip(memories, bm25_scores):
            m_vec = mem["embedding"]
            if m_vec.shape != q_vec.shape:
                m_vec = self.llm.embed(mem["content"])
                self.db.update_memory_embedding(mem["id"], m_vec)

            dense_score = max(0.0, self.cosine_similarity(q_vec, m_vec))
            semantic_score = (1.0 - w.bm25_weight) * dense_score + w.bm25_weight * bm25_score
            age_days = max(0.0, (now - float(mem["updated_at"])) / 86400.0)
            decay_factor = self.time_decay(age_days, w.decay_lambda)
            decay_score = decay_factor * float(mem["importance"])
            graph_boost = self.compute_graph_boost(query, mem.get("entities", []), graph)

            total_score = w.alpha * semantic_score + w.beta * decay_score + w.gamma * graph_boost
            if total_score <= 0.05:
                continue

            scored.append(
                {
                    "id": mem["id"],
                    "content": mem["content"],
                    "category": mem["category"],
                    "importance": float(mem["importance"]),
                    "entities": mem.get("entities", []),
                    "source_session_id": mem.get("source_session_id"),
                    "source_session_title": mem.get("source_session_title") or "Önceki Sohbet",
                    "is_cross_session": bool(
                        current_session_id is not None and mem.get("source_session_id") != current_session_id
                    ),
                    "age_days": round(age_days, 3),
                    "dense_score": round(dense_score, 4),
                    "bm25_score": round(bm25_score, 4),
                    "semantic_score": round(semantic_score, 4),
                    "decay_score": round(decay_score, 4),
                    "graph_boost": round(graph_boost, 4),
                    "total_score": round(total_score, 4),
                    "created_at": mem["created_at"],
                    "updated_at": mem["updated_at"],
                }
            )

        scored.sort(key=lambda x: x["total_score"], reverse=True)
        top_results = scored[:top_k]
        if top_results:
            self.db.touch_memories([m["id"] for m in top_results])
        return top_results

    def store_memory(
        self,
        content: str,
        category: str = "fact",
        importance: float = 0.75,
        source_session_id: str | None = None,
        entities: list[str] | None = None,
        triples: list[dict[str, str]] | None = None,
        created_at: float | None = None,
    ) -> dict[str, Any]:
        ent_list = entities or self.llm._extract_entities(content) or [category.capitalize()]
        vec = self.llm.embed(content)
        mem = self.db.add_memory(
            content=content,
            embedding=vec,
            category=category,
            importance=importance,
            source_session_id=source_session_id,
            entities=ent_list,
            created_at=created_at,
        )
        edge_triples = triples or [
            {"source": "Kullanıcı", "relation": "ilgili", "target": ent}
            for ent in ent_list[:3]
        ]
        self.db.add_graph_edges(mem["id"], edge_triples)
        self.db.log_event(
            action="ADD",
            memory_id=mem["id"],
            detail=f"Yeni anı eklendi ({category}): {content}",
            session_id=source_session_id,
        )
        return mem

    def consolidate_turn(
        self,
        session_id: str,
        user_msg: str,
        assistant_msg: str,
    ) -> list[dict[str, Any]]:
        existing = self.db.list_memories(status="active", include_embedding=False)
        extraction = self.llm.extract_memories(user_msg, assistant_msg, existing)
        operations = extraction.get("operations", [])
        events_created: list[dict[str, Any]] = []

        for op in operations:
            action = str(op.get("action", "NOOP")).upper()
            content = str(op.get("content", "")).strip()
            if not content or action == "NOOP":
                continue

            category = str(op.get("category", "fact"))
            importance = float(op.get("importance", 0.75))
            entities = [str(e) for e in (op.get("entities") or []) if str(e).strip()]
            triples = op.get("triples") or []
            target_id = op.get("target_memory_id")

            vec = self.llm.embed(content)
            new_mem = self.db.add_memory(
                content=content,
                embedding=vec,
                category=category,
                importance=importance,
                source_session_id=session_id,
                entities=entities,
            )
            self.db.add_graph_edges(new_mem["id"], triples)

            if action == "UPDATE" and target_id:
                old_mem = self.db.get_memory(str(target_id))
                if old_mem and old_mem["status"] == "active":
                    self.db.supersede_memory(old_mem["id"], new_mem["id"])
                    ev = self.db.log_event(
                        action="CONFLICT_RESOLVED",
                        memory_id=new_mem["id"],
                        detail=f"Çelişki çözüldü: '{old_mem['content']}' → '{content}'",
                        session_id=session_id,
                    )
                    events_created.append(ev)
                    continue

            ev = self.db.log_event(
                action="ADD",
                memory_id=new_mem["id"],
                detail=f"Yeni anı çıkarıldı ({category}): {content}",
                session_id=session_id,
            )
            events_created.append(ev)

        # Update session title (if still default) and episodic summary
        session = self.db.get_session(session_id)
        msgs = self.db.list_messages(session_id)
        summary = self.llm.summarize_session(msgs)
        new_title = None
        if session and session["title"] in ("Yeni Sohbet", "New Chat", ""):
            cleaned = user_msg.strip().replace("\n", " ")
            new_title = (cleaned[:38] + "…") if len(cleaned) > 38 else (cleaned or "Sohbet")
        self.db.update_session(session_id, title=new_title, summary=summary)
        return events_created

    def get_graph_payload(self) -> dict[str, Any]:
        edges = self.db.list_active_graph_edges()
        memories = self.db.list_memories(status="active", include_embedding=False)
        sessions = {s["id"]: s for s in self.db.list_sessions()}

        nodes_map: dict[str, dict[str, Any]] = {}
        links: list[dict[str, Any]] = []
        edge_seen: set[tuple[str, str, str]] = set()

        # Entity nodes & semantic triples
        for e in edges:
            src = e["source"]
            tgt = e["target"]
            src_id = f"ent:{src}"
            tgt_id = f"ent:{tgt}"
            if src_id not in nodes_map:
                nodes_map[src_id] = {
                    "id": src_id,
                    "label": src,
                    "type": "user" if src.lower() in ("kullanıcı", "user") else "entity",
                    "degree": 0,
                }
            if tgt_id not in nodes_map:
                nodes_map[tgt_id] = {
                    "id": tgt_id,
                    "label": tgt,
                    "type": "entity",
                    "degree": 0,
                }
            key = (src_id, tgt_id, e["relation"])
            if key not in edge_seen:
                edge_seen.add(key)
                links.append(
                    {
                        "source": src_id,
                        "target": tgt_id,
                        "relation": e["relation"],
                        "weight": e["weight"],
                    }
                )
                nodes_map[src_id]["degree"] += 1
                nodes_map[tgt_id]["degree"] += 1

        # Memory nodes connected to their session and entities
        for mem in memories:
            mem_node_id = f"mem:{mem['id']}"
            short_label = mem["content"][:34] + ("…" if len(mem["content"]) > 34 else "")
            nodes_map[mem_node_id] = {
                "id": mem_node_id,
                "label": short_label,
                "full_content": mem["content"],
                "category": mem["category"],
                "type": "memory",
                "degree": 1,
            }
            sid = mem.get("source_session_id")
            if sid and sid in sessions:
                sess_node_id = f"sess:{sid}"
                if sess_node_id not in nodes_map:
                    nodes_map[sess_node_id] = {
                        "id": sess_node_id,
                        "label": sessions[sid]["title"],
                        "type": "session",
                        "degree": 0,
                    }
                links.append(
                    {
                        "source": sess_node_id,
                        "target": mem_node_id,
                        "relation": "oluşturdu",
                        "weight": 0.8,
                    }
                )
                nodes_map[sess_node_id]["degree"] += 1
                nodes_map[mem_node_id]["degree"] += 1

            for ent in mem.get("entities", [])[:3]:
                ent_id = f"ent:{ent}"
                if ent_id not in nodes_map:
                    nodes_map[ent_id] = {
                        "id": ent_id,
                        "label": ent,
                        "type": "entity",
                        "degree": 0,
                    }
                links.append(
                    {
                        "source": mem_node_id,
                        "target": ent_id,
                        "relation": "içerir",
                        "weight": 0.9,
                    }
                )
                nodes_map[ent_id]["degree"] += 1
                nodes_map[mem_node_id]["degree"] += 1

        return {
            "nodes": list(nodes_map.values()),
            "edges": links,
        }
