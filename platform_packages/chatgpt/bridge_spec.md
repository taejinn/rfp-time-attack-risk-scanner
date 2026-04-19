# ChatGPT Bridge Endpoint Spec

## Purpose
Expose this repository scanner over HTTPS endpoints usable by ChatGPT Actions.

## Security
- Require bearer auth on all endpoints.
- Header: `Authorization: Bearer <BRIDGE_API_TOKEN>`
- Never log or return `UPSTAGE_API_KEY`.
- Require `BRIDGE_ALLOWED_ROOTS` and allow only files under configured absolute root directories.
- Require `BRIDGE_OUTPUT_ROOT` and allow capture outputs only under this directory.

## Input Validation
- `file_path` must be absolute path and point to existing file.
- allowed extensions: `.hwp`, `.hwpx`, `.pdf`
- `file_path` must resolve under one of `BRIDGE_ALLOWED_ROOTS` (symlink bypass blocked via resolved path check).
- reject directories and non-file paths.
- `capture_output_dir` is optional. If provided, it must be absolute and under `BRIDGE_OUTPUT_ROOT`.
- If `capture_output_dir` is omitted, bridge auto-creates a safe directory under `BRIDGE_OUTPUT_ROOT`.

## Endpoint: POST /scan
### Request
```json
{
  "file_path": "/data/rfp/sample.hwp",
  "capture_request": "4페이지 평가 항목 표만 캡처"
}
```
### Response
- Return scanner output as-is (`go_no_go_recommendation`, `risk_factors`, `is_fact_checked`, optional `captures`).

## Endpoint: POST /capture/selective
### Request
```json
{
  "file_path": "/data/rfp/sample.hwp",
  "capture_request": "2페이지 계약 조건 표만 캡처"
}
```
### Response
```json
{
  "file_path": "/data/rfp/sample.hwp",
  "captures": {
    "capture_count": 1,
    "captures": [
      {
        "category": "table"
      }
    ]
  }
}
```

## Error Contract
Return the same shape for all failures:
```json
{
  "status": "error",
  "error_type": "ValueError",
  "message": "Input file does not exist ..."
}
```

## Operational Notes
- Keep scanner output shape backward compatible.
- Surface non-200 API failures with concise error messages.
- Preserve artifact paths (`captures_json`, `captures_markdown`, image/table files).
- Groundedness is strict by default; if dedicated endpoint is unavailable, return error.
- Local fallback is opt-in only: `GROUNDEDNESS_CHAT_FALLBACK=1`.
