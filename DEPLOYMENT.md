# Deployment & Operations Notes

Practical notes for running and deploying the Resonance Engine. Secrets live in
`.env` (gitignored) — never commit it.

## 1. Login "Failed to fetch" (this network only)
The teacher/student login calls Supabase Auth directly from the **browser**. On a
network that performs **TLS interception** (corporate proxy / self-signed root CA),
the browser cannot verify `https://*.supabase.co` and the request fails with
`Failed to fetch`. Supabase itself is healthy — the backend reaches it fine because
on Windows it connects with certificate verification disabled
(`resoencoder/core/supabase_factory.py`, `verify = sys.platform != "win32"`).

**Fixes (pick one):**
- Install/trust the proxy's root CA in the OS/browser certificate store, **or**
- Use a network without TLS interception, **or**
- For local dev only, the backend already runs with `AUTH_ENABLED=false`, so the
  app works without a Supabase login.

## 2. LLM provider (OpenRouter + Mistral)
Primary provider is **OpenRouter**, model **`mistralai/mistral-large`**.
- `.env`: `OPENROUTER_API_KEY=sk-or-v1-…`, `PRIMARY_PROVIDER=openrouter`,
  `LLM_MODEL_NAME=mistralai/mistral-large`.
- The OpenRouter provider uses an **insecure HTTP client** (`_insecure_http_client`,
  `LLM_INSECURE_SSL=1`), so it works on the TLS-intercepting network (Gemini/direct
  Anthropic do **not** — they fail the SSL cert check).
- Fallback chain (if OpenRouter is down): `gemini → xai → cerebras → groq`
  (configurable via `LLM_FALLBACK_PROVIDERS`). Note `xai`/`cerebras` default model
  ids may be stale on some accounts.
- Model availability is per-account: `anthropic/claude-*` returned
  `404 "No endpoints found"` on this account; `mistralai/mistral-large`,
  `mistralai/mistral-small-3.2-24b-instruct`, `mistralai/mistral-nemo`, and
  `openai/gpt-4o-mini` work. Validate a key with:
  `GET https://openrouter.ai/api/v1/auth/key` → `200` means valid.

## 3. Backend launch (local dev)
Models are loaded from the local HuggingFace/PaddleX cache; offline flags avoid the
blocked HF metadata check on this network:
```
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 AUTH_ENABLED=false \
  .venv/Scripts/python -m resoencoder.server.main
```
- `HF_HUB_OFFLINE` / `TRANSFORMERS_OFFLINE`: load Nomic/SetFit/cross-encoder from
  cache instead of hitting HuggingFace (which fails on the intercepted TLS).
- Windows requires `enable_mkldnn=False` on the Paddle OCR/formula models (already set).
- Backend runs without `--reload`; restart manually after Python changes.

## 4. Production hardening (before deploy)
- **Auth:** set `AUTH_ENABLED=true` and `SUPABASE_JWT_SECRET`; apply the RLS
  migration `supabase/20260620_rls_hardening.sql`. Data routes derive identity from
  the verified Supabase JWT (the service-role key bypasses RLS, so isolation is
  enforced in the API layer).
- **Models:** run `scripts/prefetch_paddle_models.py` and warm the HF cache
  (Nomic embed, SetFit, cross-encoder). Decide GPU vs CPU.
- **Secrets:** confirm `.env` is never baked into the image; inject env at runtime.

## 5. Graph maintenance
- **Cross-chapter linking:** when several documents are committed to one resoclass,
  concepts are bridged automatically (`reconnect_room` runs post-commit). To
  re-bridge an existing room manually:
  `POST /admin/reconnect/{room_id}` with header `X-Jules-Token: <JULES_API_KEY>`.
- **Duplicate hygiene:** uploading the same file via both the dashboard
  (command-center) and a resoclass creates two node sets (one per scope). Prefer a
  single ingestion path per file; duplicate command-center copies add noise to the
  shared FAISS index.
- **Reset:** `POST /admin/reset` (Jules token) wipes the graph for a clean re-ingest.
