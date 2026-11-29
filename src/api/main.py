"""Phase 7: FastAPI app.

Stateless and PII-safe by design: no request body is ever logged or stored, and error
responses never echo the user's message.
"""
from __future__ import annotations

import logging
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from src.api.schemas import ChatRequest, ChatResponse, HealthResponse
from src.config import ROOT, settings
from src.generation import pipeline

log = logging.getLogger("faq.api")
_root = logging.getLogger("faq")  # parent of faq.api and faq.pipeline (reason codes, never user text)
if not _root.handlers:  # uvicorn only configures its own loggers
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    _root.addHandler(_h)
    _root.setLevel(logging.INFO)

RATE_LIMIT = 30          # requests ...
RATE_WINDOW_SECONDS = 60  # ... per window, per client IP
_hits: dict[str, deque] = defaultdict(deque)


def _rate_limited(ip: str) -> bool:
    now = time.monotonic()
    q = _hits[ip]
    while q and now - q[0] > RATE_WINDOW_SECONDS:
        q.popleft()
    if len(q) >= RATE_LIMIT:
        return True
    q.append(now)
    return False


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Warm the embedding model and open the index so the first request is fast.
    try:
        from src.embedding.embedder import get_model
        from src.embedding.store import get_collection

        get_model()
        log.info("startup: index has %d chunks", get_collection().count())
    except Exception as err:  # keep serving; /health reports the problem
        log.error("startup warm-up failed: %s", type(err).__name__)
    yield


app = FastAPI(title="HDFC MF FAQ Assistant", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.middleware("http")
async def access_log(request: Request, call_next):
    """Logs method, path, status and latency only - never headers, query or bodies."""
    start = time.perf_counter()
    response = await call_next(request)
    log.info("%s %s -> %d (%.0f ms) type=%s", request.method, request.url.path,
             response.status_code, (time.perf_counter() - start) * 1000,
             getattr(request.state, "response_type", "-"))
    return response


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    # Default handler echoes the submitted input; keep user text out of responses.
    return JSONResponse(status_code=422, content={"detail": "Invalid request. Send a message of 1-500 characters."})


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception):
    log.error("unhandled %s on %s", type(exc).__name__, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Something went wrong. Please try again."})


@app.post("/chat", response_model=ChatResponse)
def chat(body: ChatRequest, request: Request) -> ChatResponse:
    ip = request.client.host if request.client else "unknown"
    if _rate_limited(ip):
        raise HTTPException(status_code=429, detail="Too many requests. Please wait a moment.")
    result = pipeline.answer(body.message)
    request.state.response_type = result["type"]
    return ChatResponse(**result)


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    try:
        from src.embedding.store import get_collection

        count = get_collection().count()
    except Exception:
        count = 0
    llm_ok = bool(settings.groq_api_key)
    status = "unavailable" if count == 0 else ("ok" if llm_ok else "degraded")
    return JSONResponse(  # 503 when the index is missing so monitors notice
        status_code=503 if count == 0 else 200,
        content=HealthResponse(status=status, chunks_indexed=count, llm_configured=llm_ok).model_dump(),
    )


# Static UI last, so API routes take precedence. (Built in Phase 8.)
_UI = ROOT / "ui"
_UI.mkdir(exist_ok=True)
app.mount("/", StaticFiles(directory=_UI, html=True), name="ui")
