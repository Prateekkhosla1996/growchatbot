"""Typed settings loaded from config.yaml and .env."""
from __future__ import annotations

import os
from pathlib import Path
from typing import List, Optional

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


class Page(BaseModel):
    url: str
    slug: str
    scheme: str
    page_type: str  # "amc" | "scheme"


class LoadingCfg(BaseModel):
    user_agent: str
    timeout_seconds: int = 15
    retries: int = 2
    raw_dir: str = "data/raw"
    clean_dir: str = "data/clean"


class ChromaCfg(BaseModel):
    path: str
    collection: str


class RetrievalCfg(BaseModel):
    top_k: int = 4
    min_similarity: float = 0.30


class LLMCfg(BaseModel):
    provider: str
    model: str
    temperature: float = 0.1
    max_tokens: int = 200
    timeout_seconds: int = 20
    # Optional Groq reasoning control for Qwen models (e.g. "none"); omitted when null.
    reasoning_effort: Optional[str] = None


class Settings(BaseModel):
    pages: List[Page]
    loading: LoadingCfg
    embedding_model: str
    chroma: ChromaCfg
    retrieval: RetrievalCfg
    llm: LLMCfg

    @property
    def urls(self) -> List[str]:
        return [p.url for p in self.pages]

    @property
    def groq_api_key(self) -> str:
        return os.getenv("GROQ_API_KEY", "")


def load_settings(path: Path | None = None) -> Settings:
    path = path or ROOT / "config.yaml"
    with open(path, "r", encoding="utf-8") as f:
        return Settings(**yaml.safe_load(f))


settings = load_settings()
ALLOWED_URLS = frozenset(settings.urls)
