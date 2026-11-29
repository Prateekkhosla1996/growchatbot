# HDFC MF FAQ Assistant - backend + UI in one container.
# Works on Hugging Face Spaces (Docker SDK, port 7860), Render, Railway, Fly, or plain Docker.
# Needs >= 1 GB RAM (PyTorch + MiniLM + ChromaDB). Set GROQ_API_KEY as a runtime secret.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HUB_DISABLE_SYMLINKS_WARNING=1

# Non-root user (required by Hugging Face Spaces, good practice elsewhere).
RUN useradd -m -u 1000 appuser
WORKDIR /app

# CPU-only PyTorch first: keeps the image far smaller than the default CUDA build.
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY --chown=appuser:appuser config.yaml ./
COPY --chown=appuser:appuser src ./src
COPY --chown=appuser:appuser ui ./ui

USER appuser
ENV HOME=/home/appuser

# Build the knowledge base at image build time: fetch the 5 allow-listed pages, chunk,
# embed (this also downloads and caches the MiniLM model). Rebuild the image to refresh data.
RUN python -m src.loading.run \
 && python -m src.chunking.run \
 && python -m src.embedding.run --reset

ENV PORT=7860
EXPOSE 7860
# --proxy-headers: behind Vercel/Spaces proxies the per-IP rate limit must see the real client IP.
CMD ["sh", "-c", "uvicorn src.api.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
