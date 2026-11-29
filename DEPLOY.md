# Deploying to production

Vercel alone cannot run this app: the backend needs ChromaDB and a vector index that must be built before
the server starts, which a Vercel function cannot do. So the backend runs in a Docker container on a host
that supports one, and Vercel serves the static UI:

```
Browser -> Vercel (static UI from ui/) --/chat, /health rewrites--> Backend container (API + index)
```

The container also serves the UI itself, so the backend URL works on its own. Vercel is optional.

**Production uses ONNX embeddings** (`EMBEDDING_BACKEND=onnx`): the same `all-MiniLM-L6-v2` model run through
ONNX Runtime instead of PyTorch. Vectors match the PyTorch ones (cosine similarity above 0.99, checked by a
test), retrieval results are identical on the test suite, and the app uses about 240 MB instead of about 550 MB,
so a 512 MB free tier is enough. Local development keeps PyTorch (`requirements.txt`); the container installs
`requirements-prod.txt` (no PyTorch).

## 1. Backend on Render (free, deploys from GitHub)

Prerequisite: the code is on GitHub (`git push origin main`), including `Dockerfile`, `requirements-prod.txt`
and `render.yaml`.

1. Sign in at https://render.com with your GitHub account and allow it to see the `growchatbot` repository.
2. **New -> Blueprint**, pick the repository. Render reads `render.yaml` (a free Docker web service).
3. When asked for `GROQ_API_KEY`, enter your Groq key. It is stored only in Render, never in the repo or image.
4. **Apply**. The first build takes about 5-10 minutes: it installs the dependencies, fetches the five pages,
   and builds the index inside the image.
5. Open `https://<service>.onrender.com/health`; expect `{"status":"ok","chunks_indexed":30,"llm_configured":true}`.
   The chat page is at the same URL's root.

Free Render services **spin down after about 15 minutes idle**; the next request takes roughly a minute to wake it.

Any other Docker host works the same way (Hugging Face Spaces with the Docker SDK and `app_port: 7860`, Railway,
Fly, a VM): build the image, set `GROQ_API_KEY`, and expose `$PORT`.

## 2. UI on Vercel (optional)

`vercel.json` serves `ui/` as a static site. Add rewrites so the page's `/chat` and `/health` calls reach the
backend (same origin, so no CORS setup):

```json
{
  "$schema": "https://openapi.vercel.sh/vercel.json",
  "framework": null,
  "buildCommand": "",
  "installCommand": "",
  "outputDirectory": "ui",
  "rewrites": [
    { "source": "/chat",   "destination": "https://<service>.onrender.com/chat" },
    { "source": "/health", "destination": "https://<service>.onrender.com/health" }
  ]
}
```

Commit and push; Vercel redeploys automatically. If the backend was asleep, the first question can time out
at the proxy; ask again after a few seconds.

## Operating notes

- **Refreshing data:** page values are baked into the image at build time. Trigger a redeploy (Render ->
  Manual Deploy, or push a commit) to re-fetch the five pages.
- **Secrets:** the Groq key lives only in the host's secret settings. `.env` is git-ignored and Docker-ignored.
- **Rate limit:** 30 requests/minute per client IP, read from `X-Forwarded-For` (the container trusts its proxy).
  Fine for a demo; it can be spoofed, so use a real gateway for anything public-scale.
- **Groq limits:** the free tier allows about 7,000 input tokens/minute; bursts wait and retry, then fall back to
  quoting the source.
- **Fetching the pages** happens from the build machine; check Groww's terms before running this beyond a demo.
- **Not tested here:** the Docker image itself (Docker is not installed on the development machine). Its build
  steps were reproduced in a clean virtualenv with only `requirements-prod.txt`, which worked end to end. If a
  host build fails, the build log will show where.
