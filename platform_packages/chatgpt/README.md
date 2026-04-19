# ChatGPT Custom GPT + Actions Package

이 디렉터리는 `RFP Time-Attack & Risk Scanner`를 ChatGPT Actions로 연결하기 위한 계약/명세/브리지 구현을 제공합니다.

## Files
- `openapi.yaml`: Actions import용 API 계약
- `bridge_spec.md`: 브리지 서버 최소 구현 명세
- `bridge_server/`: FastAPI 브리지 서버 (`/scan`, `/capture/selective`)
- `examples/`: 요청/응답 샘플(JSON)

## Runtime Requirements (Bridge Server)
- Python scanner code is this repository root.
- Required env:
  - `UPSTAGE_API_KEY`
  - `BRIDGE_API_TOKEN`
  - `BRIDGE_ALLOWED_ROOTS` (comma-separated absolute directories for input file allowlist)
  - `BRIDGE_OUTPUT_ROOT` (absolute directory; all capture outputs must be under this root)
- Optional env:
  - `RFP_CAPTURE_TEXT_PATTERN`
  - `RFP_SCANNER_DUMMY` (local contract test)
  - `GROUNDEDNESS_CHAT_FALLBACK=1` (local-only groundedness fallback mode)

## Run Bridge Server (Local)
```bash
python3 -m uvicorn app:app --app-dir platform_packages/chatgpt/bridge_server --host 127.0.0.1 --port 8787
```

## Required Endpoints
- `POST /scan`
  - 내부에서 `run_rfp_scanner(file_path, capture_output_dir, capture_request)` 호출
  - `capture_output_dir` 미지정 + capture 요청 시 서버가 `BRIDGE_OUTPUT_ROOT` 하위 안전 경로 자동 생성
  - scanner 반환 JSON을 그대로 반환
- `POST /capture/selective`
  - 내부에서 `run_rfp_scanner(..., capture_output_dir, capture_request)` 호출
  - `capture_output_dir`는 optional; 미지정 시 서버가 안전 경로 자동 생성
  - `{ "file_path": ..., "captures": ... }` 반환

## Groundedness Policy
- Default is strict: groundedness endpoint failure (including 404) returns error.
- Chat fallback is disabled by default in release and can be enabled only for local development with `GROUNDEDNESS_CHAT_FALLBACK=1`.

## Registration Steps (ChatGPT)
1. Create Custom GPT.
2. Add Action and import `openapi.yaml`.
3. Configure auth as Bearer token.
4. Test `POST /scan` and `POST /capture/selective`.

## Validation
- 계약+브리지 정합 체크:
  - `python3 scripts/validate_chatgpt_contract.py`
- 샘플 payload:
  - `platform_packages/chatgpt/examples/scan_request.sample.json`
  - `platform_packages/chatgpt/examples/scan_response.sample.json`
  - `platform_packages/chatgpt/examples/selective_capture_response.sample.json`
