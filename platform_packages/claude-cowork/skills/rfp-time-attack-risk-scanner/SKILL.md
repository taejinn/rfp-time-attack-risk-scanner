---
name: rfp-time-attack-risk-scanner
description: Analyzes Korean public RFP documents in HWP/HWPX/PDF with Upstage APIs and selectively captures requested regions (for example, "표만 캡처", "4페이지 표", "capture only tables", "RFP risk summary"). It supports document parsing, risk extraction, groundedness checks, and capture artifact export.
allowed-tools: Bash(python3 scripts/*), Read
---

# RFP Time-Attack & Risk Scanner

## What It Does
- Parses `.hwp`, `.hwpx`, and `.pdf` procurement documents with Upstage APIs.
- Returns structured risk output: `go_no_go_recommendation`, `risk_factors`, `is_fact_checked`.
- Optionally captures requested elements and exports artifacts:
`captures.json`, `captures.md`, `images/*`, `tables/*.csv`, `tables/*.json`.

## Execution Steps
1. Confirm the target file path from the user and validate that it exists.
2. Confirm `UPSTAGE_API_KEY` is set in environment.
3. Run deterministic scanner script:
   - Full scan: `python3 scripts/run_scan.py <file_path>`
   - With selective capture:
     `python3 scripts/run_scan.py <file_path> --capture-output-dir <dir> --capture-request "<request>"`
4. Summarize the JSON output in concise Korean and include saved artifact paths when capture is enabled.

## Supported Formats
- Input: `HWP`, `HWPX`, `PDF`
- Capture outputs: `PNG/JPG/WEBP` image crops + table `CSV/JSON`

## Error Handling Rules
- Deterministic operations (file validation, API invocation, JSON artifact writing) are handled by script.
- If an API call fails, return structured error payload:
`{"status":"error","error_type":"...","message":"..."}`
- API keys are never hardcoded and are read from `UPSTAGE_API_KEY`.

## Gotchas
- Upstage parse rejects overly large files (commonly around 50MB+ depending on endpoint/account limits).
- OCR quality can degrade on low-resolution scans; warn users when extracted text looks broken or sparse.
- Groundedness runs in strict mode by default; if the dedicated endpoint returns 404, the run fails.
- Local-only fallback can be enabled explicitly with `GROUNDEDNESS_CHAT_FALLBACK=1`.
- Multi-page tables may be split into separate blocks; users should request page-specific captures when precision matters.
- If no table candidates are found, selective capture can correctly return `capture_count=0`.

## References
- [Upstage API for Agents](references/upstage-for-agents.md)
- [Example prompts and outputs](examples/example-prompts.md)
