# Architecture: HDFC Mutual Fund FAQ Assistant

Derived from [PRD.md](PRD.md). This document defines the system design, module contracts, data flow, and guardrail placement. Each RAG stage is an independent implementation phase.

---

## 1. System Context

```
 ┌──────────┐   question    ┌────────────────────────┐
 │  User    │ ───────────▶  │  Chat UI (browser)     │
 │          │ ◀───────────  │  answer + 1 link       │
 └──────────┘   answer      └───────────┬────────────┘
                                        │ POST /chat
                                        ▼
                            ┌────────────────────────┐        ┌────────────────┐
                            │  FastAPI backend       │ ─────▶ │  Groq API      │
                            │  guards + RAG runtime  │ ◀───── │  (LLM)         │
                            └───────────┬────────────┘        └────────────────┘
                                        │ query
                                        ▼
                            ┌────────────────────────┐
                            │  ChromaDB (local)      │
                            │  MiniLM embeddings     │
                            └────────────────────────┘

  Offline (run once / on refresh):
  5 Groww URLs ─▶ Loading ─▶ Chunking ─▶ Embedding ─▶ ChromaDB
```

Two separate lifecycles:

| Lifecycle | When | Stages |
|---|---|---|
| **Ingestion (offline)** | Initial setup, manual refresh | Loading → Chunking → Embedding |
| **Query (online)** | Every user message | Guards → Retrieval → Generation → Validation |

---

## 2. Ingestion Pipeline (Phases 1–3)

Each phase reads the previous phase's artifact from disk, so any phase can be re-run and demoed alone.

```
Phase 1 Loading           Phase 2 Chunking          Phase 3 Embedding
────────────────          ────────────────          ─────────────────
5 URLs                    data/clean/*.json         data/chunks.jsonl
  │ fetch + parse           │ section-aware split     │ MiniLM encode
  ▼                         ▼                         ▼
data/raw/*.json           data/chunks.jsonl         chroma_db/ (collection)
data/clean/*.json
```

### Phase 1: Loading (`src/loading/`)
- **Input:** hard-coded allow-list of 5 URLs (from `config.yaml`).
- **Process:** HTTP fetch; extract content from the embedded Next.js page-state JSON (`__NEXT_DATA__`) first, fall back to a headless browser render, then HTML-to-text. No link following.
- **Output** per page:
  ```json
  { "source_url": "...", "scheme": "HDFC Mid Cap Fund Direct Growth",
    "page_type": "scheme|amc", "fetched_at": "2026-11-29T10:00:00Z",
    "text": "...", "facts": { "expense_ratio": "...", "exit_load": "...", "min_sip": "...",
                              "lock_in": "...", "riskometer": "...", "benchmark": "..." } }
  ```
- **Interface:** `python -m src.loading.run [--refresh]`

### Phase 2: Chunking (`src/chunking/`)
- **Strategy:** section/field-aware. One chunk per logical section (expense ratio & exit load, minimum investments, riskometer & benchmark, fund details/manager, tax & lock-in, FAQs, AMC overview). Sections over ~500 tokens are split with ~50-token overlap.
- **Why:** the questions are single-fact lookups; section chunks keep the fact and its label together and give clean citation granularity.
- **Chunk schema:**
  ```json
  { "id": "midcap::exit_load::0", "text": "...",
    "metadata": { "source_url": "...", "scheme": "...", "section": "exit_load",
                  "page_type": "scheme", "fetched_at": "..." } }
  ```
- **Interface:** `python -m src.chunking.run`

### Phase 3: Embedding (`src/embedding/`)
- **Model:** `sentence-transformers/all-MiniLM-L6-v2` (384-dim, local CPU).
- **Store:** ChromaDB `PersistentClient(path="chroma_db")`, collection `hdfc_mf_faq`, cosine distance. Chunk text is the document; schema metadata is stored alongside; IDs are deterministic so re-runs upsert rather than duplicate.
- **Interface:** `python -m src.embedding.run`

---

## 3. Query Pipeline (Phases 4–5)

```
user text
   │
   ▼
┌───────────────────┐  hit   ┌─────────────────────────┐
│ 1. PII guard      │ ─────▶ │ "Please don't share     │──▶ response (no log)
│ (regex)           │        │  personal information"  │
└────────┬──────────┘        └─────────────────────────┘
         │ clean
         ▼
┌───────────────────┐ advice/ ┌─────────────────────────┐
│ 2. Intent         │ perf/   │ Refusal template +      │──▶ response
│ classifier        │ ──────▶ │ 1 educational link      │
└────────┬──────────┘ other   └─────────────────────────┘
         │ factual
         ▼
┌───────────────────┐ below   ┌─────────────────────────┐
│ 3. Retrieval      │ thresh. │ "Not in sources" +      │──▶ response
│ (Chroma top-k)    │ ──────▶ │ closest page link       │
└────────┬──────────┘         └─────────────────────────┘
         │ chunks
         ▼
┌───────────────────┐
│ 4. Generation     │  Groq LLM, strict system prompt
└────────┬──────────┘
         ▼
┌───────────────────┐ fail   regenerate once, then
│ 5. Validators     │ ─────▶ fall back to templated answer
└────────┬──────────┘        from the top chunk
         │ pass
         ▼
 append "Last updated from sources: <date>" (from chunk metadata)
         ▼
 { answer, source_url, last_updated }
```

### Phase 4: Retrieval (`src/retrieval/`)
- Embed query with the same MiniLM model.
- **Scheme detection:** keyword/alias map (e.g. "mid cap", "large cap", "flexi", "ELSS", "tax saver") → Chroma `where={"scheme": ...}` filter. No match → search the whole collection.
- Top-k = 4; if the best similarity is below `min_similarity` (config), return "no answer in sources".
- **Output:** ranked chunks with text, metadata, score. The top chunk's `source_url` becomes the single citation.
- **Interface:** `python -m src.retrieval.cli "expense ratio of mid cap"`

### Phase 5: Generation (`src/generation/`)
- **Provider:** Groq chat completions; model ID read from `config.yaml` (`qwen/qwen3.8-27b`), key from `GROQ_API_KEY`.
- **System prompt rules:** answer only from the provided context; ≤3 sentences; no advice, opinions, or return figures; do not include URLs (the app attaches the citation); if the context lacks the answer, say so.
- **Reasoning tokens:** disable thinking mode where supported and strip any `<think>…</think>` block from the output.
- **Temperature:** 0–0.2.
- **Validators (post-generation):**
  | Check | Action on failure |
  |---|---|
  | ≤ 3 sentences | regenerate once, then truncate |
  | No URL / only the allow-listed citation | strip stray URLs |
  | No advice/performance language (keyword + pattern list) | replace with refusal template |
  | Citation URL ∈ 5-URL allow-list | reject |

### Guards (`src/generation/guards.py`)
- **PII guard** runs first, on the raw input, before any retrieval or LLM call. Patterns: PAN (`[A-Z]{5}[0-9]{4}[A-Z]`), Aadhaar (12 digits, optionally spaced), phone (10-digit Indian mobile, `+91`), email, OTP-like (4–8 digit numbers near "otp"), long digit strings (account numbers). Matched input is dropped and never logged.
- **Intent classifier:** rule-based first (patterns such as "should I", "buy", "sell", "better", "recommend", "best fund", "returns", "CAGR", "performance", "portfolio"); ambiguous cases go to a short LLM classification call returning one of `factual | advice | performance | out_of_scope`.

---

## 4. Components and Contracts

| Component | Path | Input → Output |
|---|---|---|
| Loader | `src/loading/` | URLs → raw/clean JSON |
| Chunker | `src/chunking/` | clean JSON → `chunks.jsonl` |
| Embedder | `src/embedding/` | chunks → ChromaDB |
| Retriever | `src/retrieval/` | query → ranked chunks |
| Guards | `src/generation/guards.py` | text → pass / blocked reason |
| Generator | `src/generation/llm.py` | query + chunks → draft answer |
| Validators | `src/generation/validators.py` | draft → final or fallback |
| Templates | `src/generation/templates.py` | refusal, PII, not-found messages |
| API | `src/api/main.py` | HTTP ↔ pipeline |
| UI | `ui/` | browser chat client |

### API

`POST /chat`

Request:
```json
{ "message": "What is the lock-in for HDFC ELSS?" }
```
Response:
```json
{ "answer": "HDFC ELSS Tax Saver Fund has a statutory lock-in of 3 years.",
  "source_url": "https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth",
  "last_updated": "2026-11-29",
  "type": "answer | refusal | not_found | pii_blocked" }
```
`GET /health` returns status and the number of chunks indexed.

The API is stateless: each request carries only the current message, nothing is stored server-side, and request bodies are never logged.

---

## 5. UI Architecture (`ui/`)

- Single-page chat: header (brand + "Facts-only. No investment advice."), scrollable message list, fixed bottom input bar.
- Empty state: welcome line and 3 clickable example-question chips.
- Message card: answer text, source link chip, "Last updated from sources: <date>". Refusals use a distinct neutral style with the educational link.
- Chat history lives only in browser memory (cleared on reload).
- Styling: white background, green accent, rounded cards, clean sans-serif font, responsive down to mobile width.
- Client-side check is advisory only; the backend PII guard is authoritative.

---

## 6. Data Model

**ChromaDB collection `hdfc_mf_faq`**

| Field | Example |
|---|---|
| id | `elss::lock_in::0` |
| document | section text |
| embedding | 384-d float vector (MiniLM) |
| metadata.source_url | one of the 5 allow-listed URLs |
| metadata.scheme | `HDFC ELSS Tax Saver Fund Direct Plan Growth` |
| metadata.section | `lock_in` |
| metadata.page_type | `scheme` or `amc` |
| metadata.fetched_at | ISO timestamp |

**Configuration (`config.yaml`)**
```yaml
urls: [ ...5 allow-listed URLs... ]
embedding_model: sentence-transformers/all-MiniLM-L6-v2
chroma: { path: chroma_db, collection: hdfc_mf_faq }
retrieval: { top_k: 4, min_similarity: 0.30 }
llm: { provider: groq, model: qwen/qwen3.8-27b, temperature: 0.1, max_tokens: 200 }
educational_links: { default: <corpus URL> }
```
Secrets live in `.env` (`GROQ_API_KEY`), which is git-ignored; `.env.example` is committed.

---

## 7. Guardrail Placement Map

| PRD constraint | Enforced at |
|---|---|
| C1 Official sources only | URL allow-list in config; validator rejects other links |
| C2 No crawling | Loader fetches only the 5 URLs, no link extraction |
| C3 No PII | PII guard (pre-retrieval), no persistence, no body logging |
| C4 No performance claims | Intent classifier, system prompt, post-validator |
| C5 ≤ 3 sentences | System prompt + validator |
| C6 One citation | Citation attached by app from top chunk metadata; LLM URLs stripped |
| C7 "Last updated" line | Appended by app from `fetched_at`, not LLM-generated |
| C8 No advice | Intent classifier, refusal template, UI disclaimer |
| C9 No back-end screenshots | Text extraction of public pages only |

---

## 8. Error Handling

| Failure | Behavior |
|---|---|
| Groq timeout / 5xx | One retry, then answer from the top retrieved chunk using a template, with its citation |
| Groq 401 / missing key | Startup health check fails with a clear message |
| Empty or missing Chroma collection | `/health` reports unhealthy; UI shows a "service not ready" message |
| Loader gets no data for a page | Ingestion aborts for that page and reports it; stale data is kept and flagged |
| Validator fails twice | Templated fallback answer from the top chunk |

---

## 9. Testing Strategy

| Level | What |
|---|---|
| Per-phase | Loader returns all 5 pages with expected facts; chunker yields metadata on every chunk; embedder count equals chunk count; retriever returns the right page for each seed question |
| Guardrail | 10+ PII inputs blocked; 10+ advice prompts refused with a link; performance prompts yield no numbers |
| Contract | Every response has exactly one allow-listed URL, ≤ 3 sentences, and a `last_updated` date |
| Eval set | About 25 Q&A pairs scored for factual accuracy and citation correctness (targets in PRD §6) |

---

## 10. Deployment (demo)

Local run: `ingest` once, then start the FastAPI app, which serves the static UI.
```
python -m src.loading.run && python -m src.chunking.run && python -m src.embedding.run
uvicorn src.api.main:app --port 8000
```
No database server, queue, or auth is needed. ChromaDB persists to a local folder, and the only external calls are to Groq and the one-time page fetch.

---

## 11. Key Decisions

| Decision | Rationale | Trade-off |
|---|---|---|
| Section-aware chunking | Fact-lookup questions; clean citation per section | Depends on page structure staying stable |
| Local MiniLM + Chroma | Free, offline, simple for a demo | Smaller embedding quality than hosted models |
| Citation attached by app, not LLM | Guarantees one valid link | LLM cannot cite a different section |
| Rule-first intent classification | Deterministic and cheap for refusals | Needs an LLM fallback for edge phrasing |
| Stateless API | Avoids PII storage by design | No multi-turn memory (each question stands alone) |
| Model ID in config | The specified Qwen ID is unverified on Groq | None |
