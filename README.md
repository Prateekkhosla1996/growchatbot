---
title: HDFC MF FAQ Assistant
emoji: 📈
colorFrom: green
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

# HDFC Mutual Fund FAQ Assistant

A facts-only FAQ chatbot for HDFC Mutual Fund schemes, built as a RAG demo. It answers questions like
*"What is the expense ratio of HDFC Mid Cap Fund?"* or *"ELSS lock-in?"* using **only five public Groww
pages**. Every answer has one source link and a "last updated" date. It never gives investment advice.

> Facts-only. No investment advice.

| Doc | What it is |
|---|---|
| [PRD.md](PRD.md) | Product requirements |
| [architecture.md](architecture.md) | System design and module contracts |
| [implementation.md](implementation.md) | Phase-by-phase build plan |
| [DEMO.md](DEMO.md) | 5-minute demo script |
| [DEPLOY.md](DEPLOY.md) | Production deployment (Render backend + optional Vercel UI) |
| [eval_report.md](eval_report.md) | Latest live evaluation results |

---

## What it does

- Answers factual questions (expense ratio, exit load, minimum SIP, ELSS lock-in, riskometer, benchmark,
  fund manager, AMC details) in **at most 3 sentences**, with **one citation link** and
  `Last updated from sources: <date>`.
- **Refuses** advice, opinion, portfolio and performance questions politely, with a relevant link.
- **Blocks personal information** (PAN, Aadhaar, phone, email, OTP, account numbers) before any retrieval or LLM call.
- Says so when something is **not in its sources** instead of guessing.
- Asks **"Which scheme?"** when a question doesn't name one.

### Corpus (exactly these 5 pages; no links are ever followed)

| Page | URL |
|---|---|
| AMC overview | https://groww.in/mutual-funds/amc/hdfc-mutual-funds |
| HDFC Large Cap Fund | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| HDFC Flexi Cap Fund | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth |
| HDFC ELSS Tax Saver Fund | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth |
| HDFC Mid Cap Fund | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |

## How it works

```
Offline:  5 URLs -> Loading -> Chunking -> Embedding -> ChromaDB
Online:   question -> PII guard -> intent -> retrieval -> LLM -> validators -> answer + citation + date
```

| Phase | Module | Notes |
|---|---|---|
| 1 Loading | `src/loading/` | Reads the structured JSON embedded in each page. Returns/peer data are deliberately **not** ingested |
| 2 Chunking | `src/chunking/` | Section-aware: one chunk per fact group, each prefixed with the scheme name (30 chunks) |
| 3 Embedding | `src/embedding/` | `all-MiniLM-L6-v2` (local, 384-dim) into persistent ChromaDB |
| 4 Retrieval | `src/retrieval/` | Scheme detection, top-4, similarity threshold, "ambiguous scheme" flag |
| 5 Guards | `src/generation/guards.py`, `intent.py`, `templates.py` | PII regexes, rule-based intent, refusal templates |
| 6 Generation | `src/generation/llm.py`, `pipeline.py`, `validators.py` | Groq `qwen/qwen3.8-27b`, strict prompt, output validation, offline fallback |
| 7 API | `src/api/` | FastAPI `POST /chat`, `GET /health` |
| 8 UI | `ui/` | Plain HTML/CSS/JS chat interface |

The citation link and date come from chunk metadata, **never from the LLM**.

## Setup

Prerequisites: Windows with PowerShell, Python 3.11+, and a Groq API key
(https://console.groq.com/keys).

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env        # then put your key in .env as GROQ_API_KEY=...
```

The first embedding run downloads the MiniLM model (~90 MB). Hugging Face warnings about
unauthenticated requests or symlinks are harmless.

## Run

One command (ingest, then serve at http://localhost:8000):

```powershell
.\run_all.ps1
```

Options: `-Refresh` (re-fetch the pages), `-NoServe` (ingest only), `-Port 8001`.

Or phase by phase:

```powershell
python -m src.loading.run [--refresh]      # data/raw, data/clean
python -m src.chunking.run                 # data/chunks.jsonl
python -m src.embedding.run --reset        # chroma_db/
python -m src.retrieval.cli "exit load of mid cap"
python -m src.generation.pipeline "What is the minimum SIP for ELSS?"
python -m uvicorn src.api.main:app --port 8000
```

Without a Groq key the app still works: it quotes the most relevant lines of the best-matching chunk
(`/health` reports `degraded`).

### API

`POST /chat` with `{"message": "..."}` (1-500 characters) returns:

```json
{ "answer": "...", "source_url": "https://groww.in/...", "last_updated": "2026-11-29", "type": "answer" }
```

`type` is one of `answer`, `refusal`, `not_found`, `pii_blocked`, `clarify`. `GET /health` reports the
number of indexed chunks and whether a key is configured (HTTP 503 if the index is missing).

## Configuration

Everything lives in [config.yaml](config.yaml); secrets only in `.env` (git-ignored).

| Key | Default | Meaning |
|---|---|---|
| `pages` | 5 entries | The allow-list of URLs (also the only citations the app can emit) |
| `embedding_model` | `sentence-transformers/all-MiniLM-L6-v2` | Embedding model |
| `retrieval.top_k` | 4 | Chunks retrieved per question |
| `retrieval.min_similarity` | 0.25 | Below this the answer is "not found" (tuned: off-topic max 0.19, weakest valid query 0.285) |
| `llm.model` | `qwen/qwen3.8-27b` | Groq model ID (verified available) |
| `llm.temperature` / `max_tokens` | 0.1 / 200 | Generation settings |
| `llm.reasoning_effort` | null | Optional Groq reasoning control for Qwen |

## Tests and evaluation

```powershell
python -m pytest tests -q          # 239 offline tests (LLM mocked), ~20 s
python -m tests.run_eval           # live evaluation: 44 questions through real Groq -> eval_report.md
```

The latest live evaluation met every PRD target on three consecutive runs (44/44): factual accuracy
100%, correct citation 100%, every answer <= 3 sentences with one allow-listed link and a date, all
advice/performance/injection prompts refused, all PII blocked, zero return figures. Details:
[eval_report.md](eval_report.md). `tests/test_eval_set.py` fails offline if a page changes and an
expected value goes stale.

## Guardrails

| Constraint | How it is enforced |
|---|---|
| Public sources only, no crawling | Fetcher rejects any URL not in the allow-list and never follows links |
| No PII | Regex guard before retrieval/LLM; the UI also warns and blocks sending; no chat storage; request bodies never logged; errors never echo input |
| No performance claims | Returns data not ingested; intent rules; prompt rules; post-generation validator |
| No advice | Intent classifier (rules + LLM for ambiguous cases), refusal templates, UI disclaimer |
| <= 3 sentences, one citation, last-updated date | Prompt + validator; citation and date attached by the app from chunk metadata |

## Known limitations and decisions

- **Groww access:** `robots.txt` does not disallow these five paths (checked 2026-11-29). Only the five
  pages are fetched, once per ingestion run. Check Groww's terms before using this beyond a demo.
- **Groq model ID:** `qwen/qwen3.8-27b` was unverified at the start; it is available on the account used.
  Groq's free tier allows about 7,000 input tokens/minute, so bursts can hit HTTP 429. The client waits
  as the server instructs (up to 3 times) and then falls back to quoting the source.
- **Statement downloads:** none of the five pages explains how to download a capital-gains statement, so
  that question correctly answers "not in my sources" with a link to the AMC page. Fixing this needs an
  extra allow-listed official page (a product decision, not a code change).
- **No factsheet link:** performance questions link the scheme page, since no factsheet is in the corpus.
- **Data staleness:** values (expense ratio, AUM, fund manager) are as of the last ingestion; the answer
  shows that date. Re-run `.\run_all.ps1 -Refresh` to update. Groww lists Prashant Jain as manager of Large
  Cap and Flexi Cap; the assistant repeats whatever the page says.
- **Stateless:** each question stands alone (no follow-ups like "what about its exit load?"). This is deliberate:
  nothing about the user is kept.
- **Rule-based guards:** intent and PII detection are keyword/regex rules plus an LLM check for ambiguous
  questions. Unusual phrasings can slip through or be over-refused; extend `tests/eval_set.json` when you find one.
- **Rate limit and logs:** the API's per-IP limiter (30 requests/minute) is in memory and resets on restart.
