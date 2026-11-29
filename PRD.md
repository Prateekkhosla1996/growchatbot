# PRD: HDFC Mutual Fund FAQ Assistant (Groww)

| | |
|---|---|
| **Status** | Draft v1 – Demo / prototype |
| **Platform context** | Groww (https://groww.in/) |
| **AMC in scope** | HDFC Mutual Fund |
| **Product type** | Facts-only, RAG-based FAQ chatbot |

---

## 1. Overview

A small FAQ assistant that answers **factual** questions about selected HDFC Mutual Fund schemes (expense ratio, exit load, minimum SIP, ELSS lock-in, riskometer, benchmark, how to download statements) using **only five official public Groww pages**. Every answer carries **exactly one source link**. The assistant never gives investment advice.

The UI is a professional, Groww-style chat interface similar to Claude / ChatGPT: answers stack on top, the question input is pinned to the bottom.

### 1.1 Problem

Retail users comparing schemes, and support/content teams, repeatedly ask the same factual MF questions. Answers exist on public pages but are slow to find, and a generic LLM may hallucinate numbers or drift into advice.

### 1.2 Goals

1. Accurate, source-grounded answers to factual MF questions.
2. Zero advice, zero performance claims, zero PII handling.
3. Transparent: one citation per answer, short answers, "last updated" stamp.
4. A demo architecture where **each RAG stage is a separate, explicit implementation phase**: Loading → Chunking → Embedding → Retrieval (→ Generation).

### 1.3 Non-Goals

- Buy/sell/hold recommendations, portfolio review, scheme ranking.
- Computing or comparing returns / performance.
- Crawling any internal or linked page beyond the 5 URLs.
- User accounts, login, transactions, or any persistence of user data.
- Third-party blogs or non-official sources.

### 1.4 Target Users

| Persona | Need |
|---|---|
| Retail investor | Quick facts while comparing schemes |
| Support / content team | Consistent, cited answers to repetitive questions |

---

## 2. Scope

### 2.1 Corpus (strictly these 5 pages – no link following)

| # | Page | URL |
|---|---|---|
| 1 | AMC overview – HDFC Mutual Fund | https://groww.in/mutual-funds/amc/hdfc-mutual-funds |
| 2 | Large Cap – HDFC Large Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| 3 | Flexi Cap – HDFC Flexi Cap Direct Plan Growth | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth |
| 4 | ELSS – HDFC ELSS Tax Saver Fund Direct Plan Growth | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth |
| 5 | Mid Cap – HDFC Mid Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |

Rules: fetch only these URLs; do not follow any internal links; store the fetch timestamp per page.

### 2.2 Supported question types

- Expense ratio of `<scheme>`
- Exit load
- Minimum SIP / minimum lumpsum
- ELSS lock-in period
- Riskometer / risk level
- Benchmark
- Fund manager, AUM, launch date (if present on pages)
- How to download capital-gains / account statement
- General AMC facts (from the AMC overview page)

### 2.3 Out-of-scope questions (must be refused)

- "Should I buy/sell/invest in X?", "Which is better?", "Is this a good fund?"
- Portfolio / allocation / tax-planning advice
- Return predictions, return computation or comparison

---

## 3. Functional Requirements

### FR-1 Answering
- Answer factual queries using retrieved context only.
- **≤ 3 sentences** per answer.
- Exactly **one citation link** (the source page the answer came from).
- Footer line on every answer: `Last updated from sources: <date>` (date = ingestion timestamp of the cited page).
- If the answer is not in the corpus: say so briefly and link the most relevant corpus page. Never guess.

### FR-2 Refusal of advice / opinion
- Detect advisory, opinion, and portfolio questions.
- Respond with a polite, facts-only message plus **one relevant educational link** (e.g., the relevant scheme page or AMC page from the corpus; official AMFI/HDFC investor-education page if approved – see Open Questions).
- Example: *"I can only share factual information about schemes, not investment advice. You can review the scheme's details here: <link>."*

### FR-3 Performance-claim guard
- Do not state, compute, or compare returns. If asked, reply with a short refusal and link the scheme page / official factsheet.

### FR-4 PII guard
- Detect PAN, Aadhaar, account numbers, OTPs, emails, phone numbers in input (regex + heuristics) **before** retrieval or LLM call.
- If detected: do not process, do not log, show "Please don't share personal information" message.
- No server-side storage of chat content; no PII in logs.

### FR-5 UI
- Welcome line + **3 example questions** (clickable chips), e.g.:
  1. "What is the expense ratio of HDFC Mid Cap Fund?"
  2. "What is the lock-in period for HDFC ELSS Tax Saver Fund?"
  3. "How do I download my capital-gains statement?"
- Persistent note: **"Facts-only. No investment advice."**
- Layout: scrollable conversation on top, input box fixed at bottom, send button, streaming/typing indicator.
- Each answer shows: answer text, source link chip, "Last updated from sources" line.
- Professional fintech look (Groww-like: clean white background, green accent, rounded cards, Inter-style font), responsive for mobile.
- Disclaimer snippet visible in the UI at all times.

---

## 4. RAG Architecture (phased)

Each stage is an independent module with its own input/output contract, tests, and CLI entry point so it can be built, demoed, and verified in isolation.

```
Loading → Chunking → Embedding → Retrieval → Generation → UI
 (raw)     (chunks)   (vectors)   (top-k)     (answer)
```

| Phase | Stage | Responsibility | Output |
|---|---|---|---|
| 1 | **Loading** | Fetch the 5 URLs, extract clean text + key facts (handle JS-rendered content, e.g. embedded `__NEXT_DATA__` JSON or headless render). Save raw + cleaned text with `source_url`, `scheme_name`, `fetched_at`. | `data/raw/*.json`, `data/clean/*.json` |
| 2 | **Chunking** | Split cleaned text into chunks. Chosen strategy: **section/field-aware chunking** – one chunk per logical section (e.g. "Expense ratio & exit load", "Minimum investments", "Riskometer & benchmark", "Fund details", "FAQs") with ~300–500 token cap and ~50 token overlap for long sections. Every chunk carries metadata: `source_url`, `scheme`, `section`, `fetched_at`. | `data/chunks.jsonl` |
| 3 | **Embedding** | Embed chunks with **`sentence-transformers/all-MiniLM-L6-v2`** (384-dim, local, no API). Persist into **ChromaDB** (persistent client, one collection, cosine similarity). | `chroma_db/` |
| 4 | **Retrieval** | Embed query → top-k (k≈4) from ChromaDB, optional metadata filter by detected scheme (e.g. query mentions "Mid Cap"), similarity threshold to detect "not in corpus". Returns chunks + source URLs. | ranked chunks |
| 5 | **Generation** | Groq LLM (**`qwen/qwen3.8-27b`**, via Groq API; model ID kept in config – see Risks) with a strict system prompt: use only provided context, ≤3 sentences, no advice, no returns, cite exactly one URL. Pre-LLM guards (PII, advice classifier) and post-LLM validators (sentence count, single link, link ∈ corpus). | final answer JSON |
| 6 | **App / UI** | Backend API (FastAPI) + frontend chat UI. | working prototype |

### 4.1 Tech stack

| Concern | Choice |
|---|---|
| Language | Python 3.11+ (backend), HTML/CSS/JS or React for UI |
| Embeddings | all-MiniLM-L6-v2 (sentence-transformers) |
| Vector DB | ChromaDB (persistent, local) |
| LLM | Groq API – `qwen/qwen3.8-27b` (key via `GROQ_API_KEY` env var; never committed) |
| API | FastAPI, `POST /chat` |
| Config | `.env` + `config.yaml` (model name, k, threshold, URLs) |

### 4.2 Query pipeline (runtime)

1. Input sanitization → **PII check** (block if hit).
2. **Intent classifier** (rule-based + LLM fallback): `factual` | `advice/opinion` | `performance` | `out_of_scope`.
3. If not `factual` → templated refusal + educational link (no retrieval/LLM needed).
4. Retrieve top-k chunks → if below similarity threshold → "not available in sources" + closest page link.
5. Generate answer with context → validate (≤3 sentences, exactly 1 allowed URL) → append `Last updated from sources: <date>`.
6. Return `{answer, source_url, last_updated}`.

### 4.3 Suggested repo layout

```
groww-chatbot/
├── PRD.md
├── config.yaml
├── .env.example
├── data/            # raw, clean, chunks
├── chroma_db/
├── src/
│   ├── loading/     # phase 1
│   ├── chunking/    # phase 2
│   ├── embedding/   # phase 3
│   ├── retrieval/   # phase 4
│   ├── generation/  # phase 5 (prompts, guards, validators)
│   └── api/         # FastAPI app
├── ui/              # frontend
└── tests/
```

---

## 5. Constraints & Guardrails (non-negotiable)

| # | Constraint | How enforced |
|---|---|---|
| C1 | Public official sources only; no third-party blogs | Corpus allow-list of 5 URLs; validator rejects any other link |
| C2 | No scraping of internal/linked pages | Loader hard-coded to 5 URLs, no link following |
| C3 | No PII accepted or stored | Input regex guard, no chat persistence, log scrubbing |
| C4 | No performance claims / return computation | Intent guard + system prompt + factsheet link |
| C5 | Answers ≤ 3 sentences | Prompt + post-generation validator (truncate/regenerate) |
| C6 | Exactly one citation link per answer | Output schema + validator |
| C7 | "Last updated from sources: <date>" on every answer | Appended by app from chunk metadata, not by LLM |
| C8 | No investment advice | Intent classifier + refusal template + UI disclaimer |
| C9 | No back-end screenshots of the Groww app | Text extraction from public pages only |

---

## 6. Success Metrics / Acceptance Criteria

**Demo acceptance**
- [ ] Each phase (Loading, Chunking, Embedding, Retrieval) runs standalone and produces its documented artifact.
- [ ] All 5 pages ingested; chunks in ChromaDB carry `source_url`, `scheme`, `section`, `fetched_at`.
- [ ] 100% of answers contain exactly one corpus URL and the "Last updated" line.
- [ ] 100% of answers ≤ 3 sentences.
- [ ] Advice prompts ("Should I buy HDFC Mid Cap?") refused with an educational link in 10/10 test cases.
- [ ] Prompts containing PAN/Aadhaar/phone/email/OTP are blocked in 10/10 test cases.
- [ ] Return/performance questions never produce numbers; link to factsheet/scheme page instead.
- [ ] UI shows welcome line, 3 example questions, and "Facts-only. No investment advice." note; input pinned to bottom.

**Quality eval set (≈ 25 Q&A):** ≥ 90% factual accuracy against page content, ≥ 95% correct citation page, 0 advice leaks.

---

## 7. Risks & Open Questions

| Item | Note / Mitigation |
|---|---|
| **LLM model ID** | `qwen/qwen3.8-27b` was specified; verify it exists on the Groq console before build. Model ID lives in config so it can be swapped (e.g., to another Qwen/Llama model on Groq) with no code change. |
| **JS-rendered pages** | Groww pages are Next.js; plain HTML fetch may miss data. Mitigate by parsing embedded page-state JSON or using a headless browser, for these 5 URLs only. Confirm scraping is permitted by Groww's ToS/robots for the demo. |
| **Data staleness** | Expense ratio, AUM, etc. change. Surface `fetched_at`; provide a manual `refresh` command for the Loading phase. |
| **Statement-download question** | May not be present on the 5 pages. Decision needed: answer from the AMC overview page if available, else respond "not in sources" with the AMC page link. |
| **Educational link for refusals** | Corpus-only links vs. an official AMFI / HDFC AMC investor-education page. Default: corpus pages; confirm if an extra allow-listed official link is acceptable. |
| **Factsheet link** | Performance questions should link an official factsheet; none is in the 5 URLs. Default: link the scheme's Groww page. Confirm whether to allow-list the HDFC AMC factsheet URL. |
| **Qwen "thinking" output** | Qwen models may emit reasoning tokens; strip them / disable thinking so the ≤3-sentence rule holds. |

---

## 8. Delivery Plan (suggested)

| Phase | Deliverable |
|---|---|
| 0 | Repo scaffold, config, env, URL allow-list |
| 1 | Loading – 5 pages fetched & cleaned |
| 2 | Chunking – section-aware chunks + metadata |
| 3 | Embedding – MiniLM → ChromaDB |
| 4 | Retrieval – top-k + scheme filter + threshold, CLI demo |
| 5 | Generation – Groq LLM, guards, validators, refusal templates |
| 6 | API + chat UI, disclaimer, example chips |
| 7 | Eval set, guardrail tests, README/demo script |
