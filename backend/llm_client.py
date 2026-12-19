from __future__ import annotations

import hashlib
import json
import logging
import re
from typing import Any

import numpy as np
from google import genai
from google.genai import types

from config import settings

logger = logging.getLogger("mnemo.llm")

_TR_MAP = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
_STOPWORDS = {
    "ve", "veya", "ile", "bir", "bu", "şu", "o", "da", "de", "mi", "mı", "mu", "mü",
    "ben", "sen", "biz", "siz", "için", "icin", "gibi", "kadar", "hakkında", "hakkinda",
    "bana", "beni", "benim", "sana", "ne", "nasıl", "nasil", "neden", "ama", "fakat",
    "çok", "cok", "daha", "en", "var", "yok", "olan", "olarak", "önceki", "onceki",
    "sohbet", "sohbette", "konuştuğumuz", "konustugumuz", "bahsettiğim", "bahsettigim",
    "the", "and", "for", "with", "that", "this", "from", "about", "what", "how",
}
_UPDATE_CUES = (
    "ertelendi", "değişti", "degisti", "artık", "artik", "yerine", "taşındım", "tasindim",
    "iptal", "güncelle", "guncelle", "vazgeçtim", "vazgectim", "postponed", "changed",
    "moved", "instead", "updated", "no longer", "switched",
)
_DAYS = ("pazartesi", "salı", "sali", "çarşamba", "carsamba", "perşembe", "persembe", "cuma", "cumartesi", "pazar", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_KNOWN_ENTITIES = [
    "Matematik", "PyTorch", "Python", "Gemini", "FastAPI", "React", "TypeScript",
    "NumPy", "SciPy", "SymPy", "NetworkX", "SQLite", "Diferansiyel Denklemler",
    "Lineer Cebir", "İstatistik", "Olasılık", "Analiz", "Optimizasyon", "Yapay Zeka",
    "Makine Öğrenmesi", "Derin Öğrenme", "Transformer", "Mnemo", "Docker", "PostgreSQL",
]


def _normalize_text(text: str) -> str:
    return text.translate(_TR_MAP).lower()


def _tokenize(text: str) -> list[str]:
    norm = _normalize_text(text)
    tokens = re.findall(r"[a-z0-9]{2,}", norm)
    return [t for t in tokens if t not in _STOPWORDS]


class GeminiMemoryLLM:
    """Wrapper around google-genai SDK with automatic local Demo Mode fallback."""

    DEMO_EMBED_DIM = 256

    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = (api_key if api_key is not None else settings.gemini_api_key).strip()
        self._client: genai.Client | None = None
        self.last_error: str | None = None
        self._init_client()

    def _init_client(self) -> None:
        if self._api_key:
            try:
                self._client = genai.Client(api_key=self._api_key)
                self.last_error = None
            except Exception as exc:  # pragma: no cover - defensive
                logger.warning("Failed to initialize genai.Client: %s", exc)
                self._client = None
                self.last_error = str(exc)
        else:
            self._client = None

    @property
    def is_live(self) -> bool:
        return self._client is not None

    def set_api_key(self, api_key: str) -> None:
        self._api_key = api_key.strip()
        settings.gemini_api_key = self._api_key
        self._init_client()

    # --- Embeddings ---

    def _demo_embed(self, text: str) -> np.ndarray:
        vec = np.zeros(self.DEMO_EMBED_DIM, dtype=np.float32)
        tokens = _tokenize(text)
        features: list[tuple[str, float]] = []
        for tok in tokens:
            features.append((f"w:{tok}", 2.0))
            if len(tok) >= 5:
                features.append((f"s:{tok[:5]}", 1.5))
            if len(tok) >= 4:
                for i in range(len(tok) - 2):
                    features.append((f"g:{tok[i:i+3]}", 0.5))

        if not features:
            norm_text = _normalize_text(text).strip() or "empty"
            features.append((f"raw:{norm_text}", 1.0))

        for feat, weight in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % self.DEMO_EMBED_DIM
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign * weight

        norm = float(np.linalg.norm(vec))
        if norm > 1e-8:
            vec /= norm
        return vec

    def embed(self, text: str) -> np.ndarray:
        if self._client is not None:
            try:
                resp = self._client.models.embed_content(
                    model=settings.embed_model,
                    contents=text,
                )
                if resp.embeddings and resp.embeddings[0].values:
                    arr = np.asarray(resp.embeddings[0].values, dtype=np.float32)
                    norm = float(np.linalg.norm(arr))
                    if norm > 1e-8:
                        arr /= norm
                    self.last_error = None
                    return arr
            except Exception as exc:
                logger.warning("Gemini embed_content failed, using fallback embedder: %s", exc)
                self.last_error = str(exc)
        return self._demo_embed(text)

    # --- Memory Extraction & Conflict Resolution ---

    _ENTITY_STOPWORDS = {
        "ben", "sen", "biz", "siz", "merhaba", "selam", "onceki", "yeni", "sinavim", "sinav",
        "bugun", "yarin", "kullanici", "asistan", "with", "without", "share", "tabii", "ustelik",
        "cok", "iki", "ikisini", "birazdan", "burada", "gorevi", "uyg", "uygulama", "uygulamayi",
        "pro", "yaz", "kod", "guncelleyecegim", "sadece", "simdi", "evet", "hayir", "ancak",
        "ayrica", "bunun", "su", "bu", "o", "her", "tum", "kucuk", "not", "son", "ilk", "daha",
        "olan", "icin", "gibi", "kadar", "nasil", "neden", "hangi", "kim", "ama", "fakat", "ya",
        "ve", "veya", "ile", "bir", "da", "de", "mi", "mu", "tamam", "peki", "olur", "harika",
        "super", "anladim", "istemiyorum", "istiyorum", "yaptim", "yapalim", "talker", "user",
        "assistant", "system", "the", "and", "for", "from", "that", "this", "live", "voice",
        "reply", "markdown", "persona", "filler", "correcting", "handles", "casual", "chat",
        "sends", "tasks", "here", "speaks", "your", "continue", "last", "line", "mentions",
        "instructions", "sinif", "donem", "detayli", "ozet", "kisa", "net", "basit", "ozel",
    }

    def _extract_entities(self, text: str) -> list[str]:
        found: list[str] = []
        seen_norm: set[str] = set()
        low = text.lower()
        norm_text = _normalize_text(text)

        def _add(ent: str) -> None:
            key = _normalize_text(ent).strip()
            if not key or len(key) < 2 or key in self._ENTITY_STOPWORDS or key in seen_norm:
                return
            seen_norm.add(key)
            found.append(ent)

        # Known domain entities
        for ent in _KNOWN_ENTITIES:
            if ent.lower() in low:
                _add(ent)

        # CamelCase / mixed-case project names (e.g., MatNot, LectureNotes, FastAPI, PyTorch, Graphify)
        for match in re.findall(r"\b[A-ZÇĞİÖŞÜ][a-zçğıöşü0-9]+[A-ZÇĞİÖŞÜ][A-Za-zÇĞİÖŞÜçğıöşü0-9]*\b", text):
            _add(match)

        # Capitalized proper nouns / acronyms (filtered heavily against stopwords)
        for match in re.findall(r"\b[A-ZÇĞİÖŞÜ][a-zçğıöşüA-Z0-9]{2,}\b", text):
            _add(match)

        if "sınav" in low or "sinav" in norm_text:
            _add("Sınav")
        if "proje" in low or "project" in low:
            _add("Proje")
        return found[:6]

    @staticmethod
    def _classify_category(text: str) -> tuple[str, float]:
        norm = _normalize_text(text)
        if any(k in norm for k in ("sinav", "vize", "final", "teslim", "deadline", "cuma", "pazartesi", "sali", "carsamba", "persembe", "tarih", "ertelendi")):
            return "deadline", 0.92
        if any(k in norm for k in ("proje", "uygulama", "gelistir", "kur", "github", "model", "ajan", "pytorch", "fastapi", "react")):
            return "project", 0.88
        if any(k in norm for k in ("ogrenci", "matematik", "ders", "bolum", "universite", "calis", "okuyorum")):
            return "study", 0.85
        if any(k in norm for k in ("severim", "tercih", "isterim", "sevmem", "prefer", "like", "love", "hate")):
            return "preference", 0.80
        return "fact", 0.72

    @staticmethod
    def _is_question_only(text: str) -> bool:
        stripped = text.strip()
        if not stripped:
            return True
        norm = _normalize_text(stripped)
        if stripped.endswith("?") and not any(cue in norm for cue in ("ben ", "ogrenciyim", "calisiyorum", "sinavim", "projem", "ertelendi", "degisti", "tercih")):
            return True
        question_starters = ("ne ", "nasil ", "neden ", "kim ", "hangi ", "kac ", "onceki ", "gecen ", "hatirliyor", "ozetle", "plan cikar", "soyle")
        if any(norm.startswith(q) for q in question_starters) and len(stripped) < 120 and not any(cue in norm for cue in ("ertelendi", "degisti", "ben ", "sinavim")):
            return True
        return False

    def _find_update_target(self, clause: str, existing_memories: list[dict[str, Any]]) -> str | None:
        norm_clause = _normalize_text(clause)
        has_update_cue = any(cue in norm_clause for cue in _UPDATE_CUES)
        clause_tokens = set(_tokenize(clause))
        clause_days = {d for d in _DAYS if d in norm_clause}

        best_id: str | None = None
        best_overlap = 0
        for mem in existing_memories:
            if mem.get("status", "active") != "active":
                continue
            mem_norm = _normalize_text(mem["content"])
            mem_tokens = set(_tokenize(mem["content"]))
            overlap = len(clause_tokens & mem_tokens)
            mem_days = {d for d in _DAYS if d in mem_norm}
            day_changed = bool(clause_days and mem_days and clause_days != mem_days)
            same_subject = (
                ("sinav" in norm_clause and "sinav" in mem_norm)
                or ("proje" in norm_clause and "proje" in mem_norm)
                or overlap >= 2
            )
            if (has_update_cue and same_subject) or (day_changed and same_subject):
                score = overlap + (3 if day_changed else 0) + (2 if has_update_cue else 0)
                if score > best_overlap:
                    best_overlap = score
                    best_id = mem["id"]
        return best_id

    def _demo_extract_memories(self, user_msg: str, existing_memories: list[dict[str, Any]]) -> dict[str, Any]:
        if self._is_question_only(user_msg):
            return {"operations": []}

        # Split compound sentences into meaningful memory clauses
        raw_clauses = re.split(r"[.!?\n]+|(?:\s+ve\s+(?=[a-zçğıöşüA-ZÇĞİÖŞÜ]))|,\s*(?=(?:ayrıca|ayrica|sınavım|sinavim|projem|hedefim|artık|artik))", user_msg)
        clauses = [c.strip(" ,;:") for c in raw_clauses if len(c.strip(" ,;:")) >= 10]
        if not clauses and len(user_msg.strip()) >= 10:
            clauses = [user_msg.strip()]

        operations: list[dict[str, Any]] = []
        existing_norms = {_normalize_text(m["content"]): m for m in existing_memories if m.get("status", "active") == "active"}

        for clause in clauses:
            norm_clause = _normalize_text(clause)
            # Skip purely interrogative fragments
            if clause.endswith("?") or any(norm_clause.startswith(p) for p in ("bana ", "ne ", "nasil ", "onceki ", "bu konuda ")):
                if not any(cue in norm_clause for cue in _UPDATE_CUES):
                    continue

            if norm_clause in existing_norms:
                continue

            category, importance = self._classify_category(clause)
            entities = self._extract_entities(clause)
            target_id = self._find_update_target(clause, existing_memories)

            triples: list[dict[str, str]] = []
            if entities:
                subject = "Kullanıcı"
                for ent in entities[:3]:
                    rel = {
                        "study": "çalışıyor",
                        "project": "geliştiriyor",
                        "deadline": "planladı",
                        "preference": "tercih_ediyor",
                    }.get(category, "ilgili")
                    triples.append({"source": subject, "relation": rel, "target": ent})
                if len(entities) >= 2:
                    triples.append({"source": entities[0], "relation": "bağlantılı", "target": entities[1]})

            operations.append(
                {
                    "action": "UPDATE" if target_id else "ADD",
                    "content": clause,
                    "category": category,
                    "importance": importance,
                    "target_memory_id": target_id,
                    "entities": entities or [category.capitalize()],
                    "triples": triples,
                }
            )

        return {"operations": operations[:4]}

    def extract_memories(
        self,
        user_msg: str,
        assistant_msg: str,
        existing_memories: list[dict[str, Any]],
    ) -> dict[str, Any]:
        if self._client is None:
            return self._demo_extract_memories(user_msg, existing_memories)

        existing_summary = [
            {"id": m["id"], "content": m["content"], "category": m["category"]}
            for m in existing_memories[:30]
            if m.get("status", "active") == "active"
        ]
        prompt = (
            "Sen bir uzun süreli sohbet hafıza çıkarım ajanısın. Görevin kullanıcının mesajından "
            "gelecek sohbetlerde hatırlanması gereken kalıcı bilgileri çıkarmaktır (kimlik, eğitim/ders, "
            "proje, tercihler, tarihler/teslimler, alınan kararlar). Sadece anlık soru veya selamlaşma varsa boş liste döndür.\n\n"
            "Eğer yeni bilgi mevcut aktif hafızalardan biriyle ÇELİŞİYORSA veya onu GÜNCELLİYORSA "
            "(ör. sınav tarihi değiştiyse, tercih güncellendiyse), action='UPDATE' kullan ve 'target_memory_id' alanına güncellenen eski hafızanın id'sini yaz.\n"
            "Zaten birebir aynı bilgi varsa onu tekrar ekleme.\n\n"
            f"Mevcut Aktif Hafızalar:\n{json.dumps(existing_summary, ensure_ascii=False)}\n\n"
            f"Kullanıcı Mesajı: {user_msg}\n"
            f"Asistan Cevabı: {assistant_msg}\n\n"
            "Şu JSON şemasına tam uyan bir yanıt döndür:\n"
            '{"operations": [{"action": "ADD" | "UPDATE", "content": "Kısa, tekil, net bilgi cümlesi", '
            '"category": "fact" | "preference" | "project" | "deadline" | "study", '
            '"importance": 0.1 ile 1.0 arası float, "target_memory_id": null veya string, '
            '"entities": ["Varlık1", "Varlık2"], '
            '"triples": [{"source": "Kullanıcı", "relation": "ilişki", "target": "Varlık1"}]}]}'
        )
        try:
            resp = self._client.models.generate_content(
                model=settings.chat_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.1,
                ),
            )
            parsed = json.loads(resp.text or "{}")
            if isinstance(parsed, dict) and isinstance(parsed.get("operations"), list):
                self.last_error = None
                return parsed
        except Exception as exc:
            logger.warning("Gemini extract_memories failed, falling back to demo extractor: %s", exc)
            self.last_error = str(exc)

        return self._demo_extract_memories(user_msg, existing_memories)

    # --- Session Summarization ---

    def summarize_session(self, messages: list[dict[str, Any]]) -> str:
        user_turns = [m["content"].strip() for m in messages if m["role"] == "user"]
        if not user_turns:
            return ""
        if self._client is None:
            joined = " | ".join(t[:90] for t in user_turns[-2:])
            return joined[:180]

        transcript = "\n".join(f"{m['role']}: {m['content'][:250]}" for m in messages[-8:])
        try:
            resp = self._client.models.generate_content(
                model=settings.chat_model,
                contents=(
                    "Aşağıdaki sohbeti gelecekteki sohbetlerde hatırlanmak üzere 1-2 kısa Türkçe cümleyle özetle. "
                    "Ana konu, önemli bilgiler ve kararları koru:\n\n" + transcript
                ),
                config=types.GenerateContentConfig(temperature=0.2),
            )
            if resp.text:
                self.last_error = None
                return resp.text.strip()[:260]
        except Exception as exc:
            logger.warning("Gemini summarize_session failed: %s", exc)
            self.last_error = str(exc)

        joined = " | ".join(t[:90] for t in user_turns[-2:])
        return joined[:180]

    # --- Chat Generation ---

    def generate_reply(
        self,
        session_messages: list[dict[str, Any]],
        recalled_memories: list[dict[str, Any]],
        session_summaries: list[dict[str, Any]],
        user_message: str,
    ) -> str:
        if self._client is not None:
            memory_block = (
                "\n".join(
                    f"- [{m.get('source_session_title') or 'Önceki Sohbet'} | skor={m['total_score']:.2f}] {m['content']}"
                    for m in recalled_memories
                )
                or "Henüz eşleşen uzun süreli hafıza yok."
            )
            summary_block = (
                "\n".join(
                    f"- {s['title']}: {s['summary']}"
                    for s in session_summaries
                    if s.get("summary")
                )
                or "Henüz önceki sohbet özeti yok."
            )
            system_instruction = (
                "Sen Mnemo, kullanıcıyla yaptığı tüm sohbetler arasında kalıcı hafızaya sahip akıllı bir Gemini asistanısın. "
                "Kullanıcı yeni bir sohbet açtığında bile aşağıdaki hatırlanan anıları ve önceki sohbet özetlerini doğal şekilde kullan. "
                "Bilmediğin veya hafızada olmayan geçmiş detayları uydurma; hatırladığın bilgileri net ve yardımcı şekilde bağla.\n\n"
                f"### Hatırlanan Uzun Süreli Anılar\n{memory_block}\n\n"
                f"### Önceki Sohbet Özetleri\n{summary_block}"
            )
            contents: list[types.Content] = []
            for msg in session_messages[-12:]:
                role = "user" if msg["role"] == "user" else "model"
                contents.append(types.Content(role=role, parts=[types.Part.from_text(text=msg["content"])]))
            contents.append(types.Content(role="user", parts=[types.Part.from_text(text=user_message)]))

            try:
                resp = self._client.models.generate_content(
                    model=settings.chat_model,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=system_instruction,
                        temperature=0.5,
                    ),
                )
                if resp.text:
                    self.last_error = None
                    return resp.text.strip()
            except Exception as exc:
                logger.warning("Gemini generate_content failed, falling back to demo reply: %s", exc)
                self.last_error = str(exc)

        return self._demo_reply(recalled_memories, session_summaries, user_message)

    def _demo_reply(
        self,
        recalled_memories: list[dict[str, Any]],
        session_summaries: list[dict[str, Any]],
        user_message: str,
    ) -> str:
        norm = _normalize_text(user_message)
        lines: list[str] = []

        if recalled_memories:
            cross = [m for m in recalled_memories if m.get("is_cross_session")]
            if cross:
                lines.append("Önceki sohbetlerimizden şu bilgileri hatırladım ve bağlama dahil ettim:")
            else:
                lines.append("Hafızamdaki ilgili kayıtlarla devam ediyorum:")
            for m in recalled_memories[:4]:
                src = m.get("source_session_title") or "Önceki Sohbet"
                lines.append(f"- **{src}** (skor `{m['total_score']:.2f}`): {m['content']}")

            if any(k in norm for k in ("plan", "program", "calis", "oneri", "ne yap", "hatirliyor", "ozet")):
                lines.append("")
                lines.append(
                    "Bu bilgilere göre adım adım ilerleyebiliriz: önceliği yaklaşan teslim/sınav tarihine verip, "
                    "projenle paralel ilerleyecek günlük bloklar çıkarabiliriz. İstersen detaylandırayım."
                )
            elif any(cue in norm for cue in _UPDATE_CUES):
                lines.append("")
                lines.append("Bu değişikliği hafızamda **güncelleme / çelişki çözümü** olarak işledim; sonraki sohbetlerde artık güncel bilgiyi kullanacağım.")
            else:
                lines.append("")
                lines.append("Not edildi! Yeni bir sohbet açsan bile bu bağlamı otomatik hatırlayacağım.")
        else:
            if session_summaries:
                lines.append("Önceki sohbet kayıtların mevcut; bu mesajındaki bilgileri de uzun süreli hafızaya işliyorum.")
            else:
                lines.append("Anladım! Paylaştığın kalıcı bilgileri çıkarıp uzun süreli hafızaya ve bilgi grafına ekliyorum.")
            lines.append("Yeni bir sohbet açtığında bu konularla ilgili soru sorarsan doğrudan hatırladığımı görebilirsin.")

        if self.last_error:
            lines.append("\n> *Not: Gemini API çağrısında hata alındı (`Demo Modu` yanıtı üretildi). Sağ üst/sol Ayarlar'dan API anahtarını kontrol edebilirsin.*")
        else:
            lines.append("\n> *Yerel Demo Modu aktif — gerçek Gemini yanıtları için sol paneldeki **API Ayarları**'ndan `GEMINI_API_KEY` ekleyebilirsin.*")
        return "\n".join(lines)
