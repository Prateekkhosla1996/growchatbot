# HDFC MF FAQ Assistant - backend + UI in one container.
# Runs on Render, Hugging Face Spaces (Docker SDK), Railway, Fly, or plain Docker.
# Embeddings use ONNX Runtime (no PyTorch): ~240 MB RAM, so a 512 MB free tier is enough.
# Set GROQ_API_KEY as a runtime secret.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    EMBEDDING_BACKEND=onnx

# Non-root user (required by Hugging Face Spaces, good practice elsewhere).
RUN useradd -m -u 1000 appuser
WORKDIR /app
# The app writes data/ and chroma_db/ under /app at build time, so appuser must own the folder.
RUN chown appuser:appuser /app

COPY requirements-prod.txt .
RUN pip install -r requirements-prod.txt

COPY --chown=appuser:appuser config.yaml ./
COPY --chown=appuser:appuser src ./src
COPY --chown=appuser:appuser ui ./ui

USER appuser
ENV HOME=/home/appuser

# Build the knowledge base at image build time: fetch the 5 allow-listed pages, chunk,
# embed (this also downloads and caches the MiniLM ONNX model). Rebuild to refresh data.
RUN python -m src.loading.run \
 && python -m src.chunking.run \
 && python -m src.embedding.run --reset

ENV PORT=7860
EXPOSE 7860
# --proxy-headers: behind Vercel/Render/Spaces proxies the per-IP rate limit must see the real client IP.
CMD ["sh", "-c", "uvicorn src.api.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
