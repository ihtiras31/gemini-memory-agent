# Mnemo — Persistent Cross-Chat Memory Agent for Gemini & Antigravity

![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![React 19](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![MCP](https://img.shields.io/badge/MCP-stdio%20JSON--RPC-8B5CF6)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

**Mnemo** gives Gemini, Antigravity, and Claude Code persistent cross-chat memory powered by a **hybrid Okapi BM25 + dense vector + exponential time-decay + NetworkX knowledge-graph** retrieval engine.

Start a brand-new conversation and Mnemo automatically recalls relevant facts, preferences, projects, and updated deadlines from earlier chats — while resolving contradictions and keeping a transparent audit trail.

---

## Why Mnemo?

- **True Cross-Chat Memory:** Facts shared in Session 1 are extracted, embedded, linked into a knowledge graph, and recalled in Session 2+ without repeating yourself.
- **Hybrid Mathematical Retrieval:** Combines dense cosine similarity (`gemini-embedding-001` or local deterministic fallback), morphology-aware **Okapi BM25**, **exponential time decay**, and **knowledge-graph boost** with centrality weighting.
- **Automatic Contradiction Resolution:** Updates like *"my exam is Friday"* → *"my exam moved to Monday"* mark the previous memory as `superseded` and log a `CONFLICT_RESOLVED` event rather than returning stale facts.
- **One-Command Plugin + Live Observatory:** Installs as an Antigravity / Claude Code plugin (MCP server + `/mnemo` skill + always-on rule + `SessionStart` auto-sync hook) **and** ships a modern React dashboard to inspect retrieval traces, tune scoring weights ($\alpha, \beta, \gamma, \lambda$) live, and explore the interactive memory graph.

---

## One-Command Plugin Install

```bash
# Install Antigravity plugin (MCP server + /mnemo skill + rules + SessionStart auto-sync hook)
# and index your past conversations:
./install.sh --antigravity

# Install for both Antigravity and Claude Code:
./install.sh --all
```

Once installed, use Mnemo directly in chat:
- `/mnemo sync` — Incrementally index past Antigravity transcripts
- `/mnemo recall "which song did we play on Spotify?"` — Recall facts across past sessions
- `/mnemo remember "I prefer concise TypeScript examples"` — Store a durable preference
- `/mnemo list` / `/mnemo graph` — Inspect stored memories or graph structure

To open the live Web Observatory UI (works out-of-the-box in **Demo Mode** without an API key):

```bash
./run.sh   # http://localhost:5180 (API: http://127.0.0.1:8010)
```

> Add `GEMINI_API_KEY` via the in-app **API Settings** modal or by copying `.env.example` to `.env` to enable live Gemini chat and `gemini-embedding-001` embeddings.

---

## Architecture

```mermaid
flowchart LR
    U["New Chat Message"] --> R["Hybrid Retriever\nBM25 + Cosine + Decay + Graph"]
    DB[(SQLite WAL +\nNumPy Embeddings)] --> R
    KG[(NetworkX\nKnowledge Graph)] --> R
    R -->|"Recalled Memories\n+ Session Summaries"| G["Gemini API\n(google-genai SDK)"]
    G -->|"Reply + Recall Trace"| UI["React Observatory UI"]
    G --> E["Memory Extractor\n(EXTRACT → DECIDE → LINK)"]
    E -->|"ADD / UPDATE / Resolve Conflict"| DB
    E -->|"Entity Triples"| KG
    DB --> MCP["MCP Server\n(stdio JSON-RPC 2.0)"]
    KG --> MCP
    T["Transcript Indexer\n(SessionStart Hook)"] --> DB
    T --> KG
```

---

## Mathematical Retrieval Model

Given a query $q$, every active memory $m$ is ranked by:

$$\text{Score}(m, q) = \alpha \cdot \underbrace{\big((1-w)\cdot \text{Sim}_{\cos}(e_m, e_q) + w\cdot \text{BM25}(m, q)\big)}_{\text{Hybrid Semantic Relevance}} + \beta \cdot e^{-\lambda \Delta t} \cdot \text{Importance}(m) + \gamma \cdot \text{GraphBoost}(m, q)$$

- **Hybrid Relevance ($\alpha$, $w=0.45$):** Blends dense vector cosine similarity with normalized Okapi BM25 over word tokens and 5-character stems so exact project/app names (`MatNot`, `Spotify`, `CERN`) and Turkish inflections rank accurately.
- **Exponential Time Decay ($\beta, \lambda$):** Weights each memory's importance by $e^{-\lambda \Delta t}$ ($\Delta t$ in days) so fresh facts naturally outrank stale notes.
- **Knowledge-Graph Boost ($\gamma$):** Rewards direct entity matches, 1-hop graph neighbors, and normalized node degree centrality in `NetworkX`.

---

## Benchmark Results

Evaluated on a reproducible 12-query synthetic bilingual (Turkish/English) benchmark covering exact project names, recency decay, cross-session recall, and contradiction resolution (`backend/eval/benchmark.py`):

| Configuration | Recall@1 | Recall@3 | MRR | Contradiction Resolution |
| :--- | :---: | :---: | :---: | :---: |
| Vector-Only (Baseline) | 91.7% | 100.0% | 0.958 | 100% |
| Vector + Time Decay | 100.0% | 100.0% | 1.000 | 100% |
| **Mnemo Full Hybrid (BM25+Vec+Decay+Graph)** | **100.0%** | **100.0%** | **1.000** | **100%** |

```bash
cd backend
.venv/bin/python eval/benchmark.py
```

---

## MCP Tools & Auto-Sync Hook

`backend/mcp_server.py` exposes 5 standard MCP tools over stdio JSON-RPC 2.0:

| Tool | Description |
| :--- | :--- |
| `remember` | Persist a durable fact, preference, project, deadline, or study note |
| `recall` | Retrieve top-$k$ memories with hybrid score breakdown |
| `list_memories` | List `active`, `superseded`, or `all` memories |
| `get_memory_graph` | Export active knowledge-graph nodes and edges |
| `sync_past_chats` | Incrementally index Antigravity transcripts (cleans voice preambles & noise entities) |

When installed with `./install.sh --antigravity`, `plugin/hooks.json` registers a lightweight **`SessionStart`** hook that silently runs `cli.py sync` at the start of every session.

### Manual MCP Config

```json
{
  "mcpServers": {
    "mnemo-memory": {
      "command": "/path/to/mnemo-memory/backend/.venv/bin/python",
      "args": ["/path/to/mnemo-memory/backend/mcp_server.py"]
    }
  }
}
```

---

## Development & Tests

**Backend (Python 3.12 + FastAPI):**
```bash
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/pytest -v
.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8010 --reload
```

**Frontend (React + TypeScript + Vite + Tailwind):**
```bash
cd frontend
npm install
npm run build
npm run dev -- --port 5180
```

**Screenshots:** *(Coming soon — add 1–2 screenshots of the live Memory Graph and Retrieval Trace UI after launching `./run.sh`.)*

---

<details>
<summary><strong>Türkçe Özet</strong></summary>

**Mnemo**, Gemini, Antigravity ve Claude Code için geliştirilmiş kalıcı bir çapraz-sohbet hafıza ajanı ve eklentisidir.

- **Tek komutla kurulum:** `./install.sh --antigravity` (MCP sunucusu, `/mnemo` yeteneği, otomatik `SessionStart` senkronizasyon hook'u ve her zaman aktif kural).
- **Hibrit matematiksel skorlama:** Okapi BM25 + kosinüs benzerliği + üstel unutma eğrisi ($e^{-\lambda \Delta t}$) + `NetworkX` bilgi grafı desteği.
- **Çelişki çözümü:** Güncellenen bilgilerde (ör. ertelenen sınav tarihi) eski anıyı `superseded` olarak işaretler ve işlem günlüğüne `CONFLICT_RESOLVED` kaydeder.
- **Canlı Web Arayüzü:** `./run.sh` ile `http://localhost:5180` üzerinde etkileşimli hafıza grafı, skor kırılımı ve canlı $\alpha, \beta, \gamma, \lambda$ slider'ları.
- **Demo Modu:** `GEMINI_API_KEY` olmadan yerel deterministik çıkarım ve vektörleme ile doğrudan denenebilir.

</details>

## License

[MIT](LICENSE)
