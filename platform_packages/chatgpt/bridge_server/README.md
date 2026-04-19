# Bridge Server

FastAPI bridge implementation for ChatGPT Actions.

## Endpoints
- `POST /scan`
- `POST /capture/selective`
- `GET /health`

## Required Environment
- `BRIDGE_API_TOKEN`
- `UPSTAGE_API_KEY`
- `BRIDGE_ALLOWED_ROOTS` (comma-separated absolute directories)
- `BRIDGE_OUTPUT_ROOT` (absolute directory for capture artifacts)

## Optional Environment
- `GROUNDEDNESS_CHAT_FALLBACK=1` (local-only fallback mode)
- `RFP_MAX_FILE_SIZE_MB` (default `50`)

## Local Run
```bash
python3 -m uvicorn app:app --app-dir platform_packages/chatgpt/bridge_server --host 127.0.0.1 --port 8787
```
