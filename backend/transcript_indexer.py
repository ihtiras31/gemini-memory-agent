from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from database import MemoryDB
from llm_client import GeminiMemoryLLM, _normalize_text

DEFAULT_BRAIN_DIR = Path.home() / ".gemini" / "antigravity" / "brain"

_EXTRA_APP_ENTITIES = [
    "Spotify", "YouTube", "YouTube Music", "GitHub", "Gmail", "Google Drive",
    "Google Calendar", "Notion", "Slack", "Discord", "Chrome", "Safari",
    "macOS", "AppleScript", "Automator", "Android", "Graphify", "Antigravity",
    "Claude", "Gemini", "OpenAI", "Python", "PyTorch", "FastAPI", "React",
    "TypeScript", "Vite", "SQLite", "Docker", "PostgreSQL", "Matematik",
    "Diferansiyel Denklemler", "Lineer Cebir", "İstatistik", "Olasılık",
    "Optimizasyon", "Analiz", "SymPy", "NumPy", "SciPy", "NetworkX",
    "MatNot", "LectureNotes", "Mnemo", "Lenovo", "CERN", "IELTS",
]

_VOICE_PREAMBLE_PATTERNS = (
    # Full Antigravity live-voice instruction block (may end at "correcting ..." or numbered rules)
    re.compile(
        r"With\s*,?\s*a live voice handles casual chat.*?(?:correcting\s+[a-z0-9 ,.'-]+|reply in markdown\.?\s*(?:\d+\.\s*[^.\n]+\.?)*)",
        flags=re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        r"With\s*,?\s*a live voice handles casual chat[^.\n]*(?:\.[^.\n]*){0,6}",
        flags=re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        r"Share one persona with the voice:.*?(?:\n|$)",
        flags=re.IGNORECASE,
    ),
)

_VOICE_TIMESTAMP_LINE_RE = re.compile(
    r"\[\d{4}-\d{2}-\d{2}T[\d:.\-+Z]+\]\s*(?:user|talker|assistant)\s*:\s*",
    flags=re.IGNORECASE,
)


def _strip_voice_preamble(text: str) -> str:
    cleaned = text
    for pat in _VOICE_PREAMBLE_PATTERNS:
        cleaned = pat.sub(" ", cleaned)
    # Remove numbered voice-instruction fragments if any leaked
    cleaned = re.sub(
        r"\b\d+\.\s*Share one persona with the voice[^.\n]*\.?",
        " ",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\bWithout it,\s*reply in markdown\.?",
        " ",
        cleaned,
        flags=re.IGNORECASE,
    )
    # Unwrap timestamped live-voice lines like [2026-12-11T09:33:33-08:00] talker: "..."
    cleaned = _VOICE_TIMESTAMP_LINE_RE.sub(" ", cleaned)
    cleaned = cleaned.replace('"', " ")
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,;:-")
    return cleaned


def _parse_iso_ts(raw: Any, fallback: float) -> float:
    if not isinstance(raw, str) or not raw.strip():
        return fallback
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt.timestamp()
    except ValueError:
        return fallback


def _clean_user_content(raw: str) -> str:
    text = raw
    m = re.search(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", text, flags=re.DOTALL)
    if m:
        text = m.group(1)
    text = re.sub(r"<ADDITIONAL_METADATA>.*?</ADDITIONAL_METADATA>", "", text, flags=re.DOTALL)
    text = re.sub(r"<SYSTEM_MESSAGE>.*?</SYSTEM_MESSAGE>", "", text, flags=re.DOTALL)
    text = re.sub(r"<USER_SETTINGS_CHANGE>.*?</USER_SETTINGS_CHANGE>", "", text, flags=re.DOTALL)
    text = re.sub(r"<[^>]+>", " ", text)
    text = _strip_voice_preamble(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _clean_assistant_content(raw: str) -> str:
    text = re.sub(r"```.*?```", " ", raw, flags=re.DOTALL)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


class TranscriptIndexer:
    """Indexes Antigravity conversation transcripts into Mnemo's persistent memory store."""

    def __init__(self, db: MemoryDB, llm: GeminiMemoryLLM) -> None:
        self.db = db
        self.llm = llm

    def _extract_entities_extended(self, text: str) -> list[str]:
        entities = self.llm._extract_entities(text)
        norm = _normalize_text(text)
        for ent in _EXTRA_APP_ENTITIES:
            if _normalize_text(ent) in norm and ent not in entities:
                entities.append(ent)
        return entities[:8]

    def _parse_transcript(self, path: Path, fallback_ts: float) -> list[dict[str, Any]]:
        turns: list[dict[str, Any]] = []
        current_user: dict[str, Any] | None = None

        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return []

        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue
            try:
                obj = json.loads(stripped)
            except json.JSONDecodeError:
                continue

            ev_type = obj.get("type")
            content = obj.get("content")
            ts = _parse_iso_ts(obj.get("created_at"), fallback_ts)

            if ev_type == "USER_INPUT" and isinstance(content, str):
                cleaned = _clean_user_content(content)
                if current_user is not None:
                    if current_user["user"] or current_user["assistant"]:
                        turns.append(current_user)
                current_user = {"user": cleaned, "assistant": "", "ts": ts}
            elif ev_type == "PLANNER_RESPONSE" and isinstance(content, str) and current_user is not None:
                cleaned_a = _clean_assistant_content(content)
                if cleaned_a:
                    if current_user["assistant"]:
                        current_user["assistant"] += " " + cleaned_a
                    else:
                        current_user["assistant"] = cleaned_a

        if current_user is not None and (current_user["user"] or current_user["assistant"]):
            turns.append(current_user)
        return turns

    def sync(
        self,
        brain_dir: str | Path | None = None,
        force: bool = False,
        exclude_conv_ids: set[str] | None = None,
    ) -> dict[str, Any]:
        root = Path(brain_dir).expanduser() if brain_dir else DEFAULT_BRAIN_DIR
        if not root.exists():
            return {
                "brain_dir": str(root),
                "conversations_scanned": 0,
                "conversations_indexed": 0,
                "memories_added": 0,
                "skipped_unchanged": 0,
            }

        if force:
            self.db.clear_indexed_sources()

        excluded = exclude_conv_ids or set()
        scanned = 0
        indexed = 0
        memories_added = 0
        skipped = 0

        for transcript_path in sorted(root.glob("*/.system_generated/logs/transcript.jsonl")):
            conv_id = transcript_path.parent.parent.parent.name
            if conv_id in excluded:
                continue
            scanned += 1

            try:
                stat = transcript_path.stat()
            except OSError:
                continue
            mtime = stat.st_mtime
            source_key = f"agy:{conv_id}"

            prev = self.db.get_indexed_source(source_key)
            if not force and prev and abs(float(prev["mtime"]) - mtime) < 1e-3:
                skipped += 1
                continue

            turns = self._parse_transcript(transcript_path, fallback_ts=mtime)
            if not turns:
                self.db.mark_indexed_source(source_key, mtime)
                skipped += 1
                continue

            # Pick clean title from first non-empty user turn (fallback to assistant snippet)
            title_seed = next((t["user"] for t in turns if len(t["user"].strip()) >= 4), "")
            if not title_seed:
                title_seed = next((t["assistant"] for t in turns if len(t["assistant"].strip()) >= 4), "Sohbet")
            first_title = title_seed[:48] + ("…" if len(title_seed) > 48 else "")

            # Ensure clean re-index for this conversation
            if self.db.get_session(source_key):
                self.db.delete_memories_by_session(source_key)
            else:
                self.db.create_session(title=f"[AGY] {first_title}", session_id=source_key)

            summary_parts = [
                (t["user"] if len(t["user"]) >= 4 else t["assistant"])[:90]
                for t in turns[:3]
                if t["user"] or t["assistant"]
            ]
            summary = " | ".join(summary_parts)[:240]
            self.db.update_session(source_key, title=f"[AGY] {first_title}", summary=summary)

            # Store concise, searchable turn memories (cap at 12 turns per conversation to avoid bloat)
            conv_memories = 0
            for turn in turns[:12]:
                user_txt = turn["user"].strip()
                asst_txt = turn["assistant"][:220].strip()
                if len(user_txt) < 4 and len(asst_txt) < 8:
                    continue

                if user_txt and asst_txt:
                    mem_text = f"{user_txt[:260]} → {asst_txt}"
                    entity_source = f"{user_txt} {asst_txt}"
                elif user_txt:
                    mem_text = user_txt[:300]
                    entity_source = user_txt
                else:
                    mem_text = asst_txt[:300]
                    entity_source = asst_txt

                category, importance = self.llm._classify_category(user_txt or asst_txt)
                entities = self._extract_entities_extended(entity_source)
                vec = self.llm.embed(mem_text)
                mem = self.db.add_memory(
                    content=mem_text,
                    embedding=vec,
                    category=category,
                    importance=importance,
                    source_session_id=source_key,
                    entities=entities,
                    created_at=turn["ts"],
                )
                triples = [
                    {"source": "Kullanıcı", "relation": "konuştu", "target": ent}
                    for ent in entities[:3]
                ]
                self.db.add_graph_edges(mem["id"], triples)
                conv_memories += 1
                memories_added += 1

            self.db.mark_indexed_source(source_key, mtime)
            if conv_memories > 0:
                self.db.log_event(
                    action="ADD",
                    detail=f"Antigravity sohbeti eşitlendi ({conv_memories} kayıt): [AGY] {first_title}",
                    session_id=source_key,
                )
                indexed += 1

        return {
            "brain_dir": str(root),
            "conversations_scanned": scanned,
            "conversations_indexed": indexed,
            "memories_added": memories_added,
            "skipped_unchanged": skipped,
        }
