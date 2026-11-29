# Deploying to production

Vercel alone cannot run this app: the backend needs PyTorch, MiniLM and ChromaDB (far over Vercel's
250 MB function limit), and the vector index has to be built before the server starts. So:

```
Browser -> Vercel (static UI from ui/) --/chat, /health rewrites--> Hugging Face Space (Docker: API + index)
```

The container also serves the UI itself, so the Space URL works on its own.

## 1. Backend on a Hugging Face Space (free, 16 GB RAM)

1. Sign in at https://huggingface.co and create a Space: **New Space -> SDK: Docker -> Blank**,
   hardware **CPU basic (free)**. Note the Space URL, `https://<user>-<space>.hf.space`.
2. In the Space: **Settings -> Variables and secrets -> New secret**: name `GROQ_API_KEY`, value your Groq key.
3. Push the code to the Space (HF asks for your username and an access token with *write* permission,
   created at Settings -> Access Tokens, as the password):

   ```powershell
   git remote add space https://huggingface.co/spaces/<user>/<space>
   git push space main
   ```

   The README's front matter (`sdk: docker`, `app_port: 7860`) tells Spaces how to run it.
4. Wait for the build (about 5-10 minutes: it installs CPU PyTorch, fetches the five pages, builds the
   index). Then check `https://<user>-<space>.hf.space/health`; expect `{"status":"ok","chunks_indexed":30,...}`.

Any Docker host works the same way (Render, Railway, Fly, a VM): build the image, set `GROQ_API_KEY`, give it
at least 1 GB RAM, and expose `$PORT`.

## 2. UI on Vercel

`vercel.json` already tells Vercel to serve `ui/` as a static site. Once the Space is up, add rewrites so the
page's `/chat` and `/health` calls reach it (same origin, so no CORS setup):

```json
{
  "$schema": "https://openapi.vercel.sh/vercel.json",
  "framework": null,
  "buildCommand": "",
  "installCommand": "",
  "outputDirectory": "ui",
  "rewrites": [
    { "source": "/chat",   "destination": "https://<user>-<space>.hf.space/chat" },
    { "source": "/health", "destination": "https://<user>-<space>.hf.space/health" }
  ]
}
```

Commit and push to GitHub; Vercel redeploys automatically. Then open https://growchatbot.vercel.app and ask
a question.

## Operating notes

- **Cold starts:** free Spaces sleep after about 48 hours idle; the first request wakes the container (about a minute).
- **Refreshing data:** page values are baked into the image at build time. Trigger a rebuild (Space ->
  Settings -> Factory reboot, or push a commit) to re-fetch the five pages.
- **Secrets:** the Groq key lives only in the Space's secrets. It is not in the repo or the image (`.env` is git-ignored and Docker-ignored).
- **Rate limit:** 30 requests/minute per client IP, taken from `X-Forwarded-For` (the container trusts its proxy). Good enough for a demo; it can be spoofed, so use a real gateway for anything public-scale.
- **Groq limits:** the free tier allows about 7,000 input tokens/minute; bursts wait and retry, then fall back to quoting the source.
- **Fetching the pages** happens from the build machine; check Groww's terms before running this beyond a demo.
