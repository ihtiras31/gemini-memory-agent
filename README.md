# Mnemo — Gemini Cross-Chat Memory Agent

**Mnemo**, sohbet oturumları arasında kalıcı hafıza sağlayan, **hibrit vektör + üstel unutma eğrisi (time decay) + bilgi grafı** tabanlı bir Gemini hafıza ajanıdır. Yeni bir sohbet açtığınızda önceki sohbetlerden öğrendiği bilgileri, tercihleri, projeleri ve değişen tarihleri otomatik olarak hatırlar ve çelişkileri kendi çözer.

Ayrıca aynı bellek motorunu **Antigravity / Gemini / Claude Code eklentisi** (`./install.sh`) ve **Model Context Protocol (MCP)** sunucusu olarak dışa açar; geçmiş sohbet kayıtlarını otomatik indeksleyip yeni sohbetlerde hatırlamanızı sağlar.

---

## Tek Komutla Eklenti Kurulumu (Antigravity / Claude Code)

Tıpkı `graphify` gibi, Mnemo'yu kendi bilgisayarınıza tek komutla kurup geçmiş sohbetlerinizi indeksleyebilirsiniz:

```bash
# Antigravity eklentisi (skill + always-on rule + MCP sunucusu) + geçmiş sohbet senkronizasyonu:
./install.sh --antigravity

# Hem Antigravity hem Claude Code için kur:
./install.sh --all
```

Kurulumdan sonra sohbet içinde:
- `/mnemo sync` — Geçmiş Antigravity sohbetlerini indeksler
- `/mnemo recall "spotify'dan hangi şarkıyı açmıştık?"` — Önceki sohbetlerden hatırlar
- `/mnemo remember "..."` — Kalıcı bilgi kaydeder

Ayrıca canlı hafıza grafını ve skor dağılımını görmek için web arayüzünü başlatabilirsiniz:

```bash
./run.sh   # http://localhost:5180
```

---

## Mimari

```mermaid
flowchart LR
    U["Kullanıcı Mesajı (Yeni Sohbet)"] --> R["Hybrid Retriever\nα·Sim + β·Decay + γ·Graph"]
    DB[(SQLite + NumPy\nEmbeddings)] --> R
    KG[(NetworkX\nKnowledge Graph)] --> R
    R -->|"En alakalı anılar\n+ Önceki sohbet özetleri"| G["Gemini API\n(google-genai SDK)"]
    G -->|"Yanıt + Recall İzi"| UI["React Canlı Gözlem Paneli"]
    G --> E["Memory Extractor\n(EXTRACT → DECIDE → LINK)"]
    E -->|"ADD / UPDATE / Çelişki Çöz"| DB
    E -->|"Varlık Üçlüleri (Triples)"| KG
    DB --> MCP["MCP Server (stdio JSON-RPC)"]
    KG --> MCP
```

## Matematiksel Geri Çağırma Modeli

Yeni bir sohbette sorgu ($q$) geldiğinde her aktif anı ($m$) üç bileşenli skorla sıralanır:

$$\text{Score}(m, q) = \alpha \cdot \underbrace{\big((1-w)\cdot \text{Sim}_{\cos}(e_m, e_q) + w\cdot \text{BM25}(m, q)\big)}_{\text{Hybrid Semantic}} + \beta \cdot e^{-\lambda \Delta t} \cdot \text{Importance}(m) + \gamma \cdot \text{GraphBoost}(m, q)$$

- **Hibrit Alaka ($\alpha$, Okapi BM25 + Kosinüs):** `gemini-embedding-001` (veya yerel embedding) kosinüs benzerliğini, Türkçe kök-duyarlı **Okapi BM25** skoruyla birleştirerek özel proje isimlerini (`MatNot`, `Spotify`, `CERN`) güçlü şekilde yakalar.
- **Üstel Unutma & Önem ($\beta, \lambda$):** Zamanla ($\Delta t$ gün) azalan güncellik katsayısı ve anının önem skoru.
- **Bilgi Grafı Desteği ($\gamma$):** `NetworkX` grafındaki doğrudan varlık eşleşmesi, 1-adım komşuluk ve merkezilik (degree centrality) katkısı.

## Benchmark Sonuçları (`backend/eval/benchmark.py`)

12 sorguluk sentetik Türkçe/İngilizce çoklu-sohbet, zaman aşımı ve çelişki çözümü test seti (`python backend/eval/benchmark.py`):

| Konfigürasyon | Recall@1 | Recall@3 | MRR | Çelişki Çözümü |
| :--- | :---: | :---: | :---: | :---: |
| Vector-Only (Baseline) | 91.7% | 100.0% | 0.958 | 100% |
| Vector + Time Decay | 100.0% | 100.0% | 1.000 | 100% |
| Mnemo Full Hybrid (BM25+Vec+Decay+Graph) | 100.0% | 100.0% | 1.000 | 100% |

---

## Öne Çıkan Özellikler

- **Otomatik Senkronizasyon (`SessionStart` Hook):** Eklenti kurulduğunda `hooks.json` üzerinden her yeni sohbet başlangıcında geçmiş Antigravity konuşmaları sessizce eşitlenir.
- **Gürültü Temizleme & Varlık Filtreleme:** Sesli sohbet sistem şablonları (`live voice` önekleri) ve genel bağlaç/etiket kelimeleri (`With`, `Asistan`, `Kullanıcı`) indekslenmeden temizlenir.
- **Çapraz-Sohbet Hatırlama:** 1. sohbette paylaşılan bilgiler 2. ve 3. sohbetlerde otomatik bağlama enjekte edilir.
- **Çelişki Çözümü (`CONFLICT_RESOLVED`):** *"Sınavım cuma"* → *"Sınavım pazartesiye ertelendi"* gibi güncellemelerde eski anı `superseded` olarak işaretlenir ve geçmiş izi korunur.
- **Canlı Hafıza Gözlem Paneli:**
  - **Hatırlama İzi (Retrieval Trace):** Her anının `Anlamsal`, `Güncellik/Decay` ve `Graf` skor kırılımı + canlı $\alpha, \beta, \gamma, \lambda$ slider'ları.
  - **İnteraktif Hafıza Grafı:** Sürüklenebilir SVG bilgi grafı (Kullanıcı, Varlıklar, Anılar, Sohbetler).
  - **Anılar & İşlem Günlüğü:** Tüm aktif/güncellenmiş anılar ve ajan karar geçmişi.
- **Demo Modu + Canlı Gemini Modu:** `GEMINI_API_KEY` olmadan yerel deterministik çıkarım ve embedding ile hemen denenebilir; API anahtarı eklendiğinde doğrudan `google-genai` SDK ile çalışır.
- **MCP Sunucusu:** `backend/mcp_server.py` üzerinden `remember`, `recall`, `list_memories`, `get_memory_graph` ve `sync_past_chats` araçları.

---

## Kurulum ve Çalıştırma

### 1. Tek Komutla Başlatma
```bash
./run.sh
```
Ardından tarayıcıda `http://localhost:5180` adresini açın.

> **Gemini API Anahtarı:** `.env.example` dosyasını `.env` olarak kopyalayıp `GEMINI_API_KEY=...` ekleyebilir veya uygulama içindeki **API Ayarları** penceresinden anahtarınızı girebilirsiniz.

### 2. Manuel Başlatma
**Backend (Python 3.12 + FastAPI):**
```bash
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8010 --reload
```

**Frontend (React + Vite + Tailwind):**
```bash
cd frontend
npm install
npm run dev -- --port 5180
```

### 3. Testleri Çalıştırma
```bash
cd backend
.venv/bin/pytest -v
```

### 4. MCP Sunucusu Olarak Bağlama
```json
{
  "mcpServers": {
    "mnemo-memory": {
      "command": "/path/to/mnemo-gemini-memory/backend/.venv/bin/python",
      "args": ["/path/to/mnemo-gemini-memory/backend/mcp_server.py"]
    }
  }
}
```
