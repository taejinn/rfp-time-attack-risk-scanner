<div align="center">
  <img src="docs/assets/upstage-logo.png" alt="Upstage Logo" width="92" />
  <h1>Doc Intent Capture</h1>
  <p>Document analysis, risk extraction, and selective capture powered by Upstage API</p>
  <p>
    <a href="README.md"><strong>한국어</strong></a> |
    <a href="README.en.md"><strong>English</strong></a>
  </p>
  <p>
    <img src="https://img.shields.io/badge/version-v1.0.0-2563eb" alt="Version" />
    <img src="https://img.shields.io/badge/license-MIT-16a34a" alt="License" />
    <img src="https://img.shields.io/badge/python-3.10%2B-0ea5e9" alt="Python" />
  </p>
</div>

## Overview
This skill parses public documents (`PDF`, `HWP`, `HWPX`), extracts structured risk factors,
and supports intent-based selective capture (for example, "capture tables on page 4").

## Features

### 1) Document Parsing
- Input formats: `.pdf`, `.hwp`, `.hwpx`
- Converts document content into analysis-ready text/structure

### 2) Risk Analysis
- Produces a `Go/No-Go` recommendation
- Structures risk factors into:
  - `Qualification`
  - `Personnel`
  - `Legal`

### 3) Groundedness Check
- Validates whether summaries are grounded in source content via `is_fact_checked`
- Strict mode by default

### 4) Intent-based Selective Capture
- Example requests: `capture only tables`, `capture tables on page 4`
- Output artifacts:
  - `captures.json`
  - `captures.md`
  - `images/*`
  - `tables/*.csv`, `tables/*.json`

## Core Output Schema
- `go_no_go_recommendation`
- `risk_factors`
- `is_fact_checked`
- `captures` (when capture is requested)

## Installation
```bash
python3 -m pip install -r requirements.txt
```

## Configure Upstage API Key

### macOS / Linux
```bash
export UPSTAGE_API_KEY="YOUR_UPSTAGE_API_KEY"
```

### Windows PowerShell
```powershell
$env:UPSTAGE_API_KEY="YOUR_UPSTAGE_API_KEY"
```

## Run Examples

### Example 1) Standard Scan
```bash
python3 skills/rfp-time-attack-risk-scanner/scripts/run_scan.py \
  samples/public/demo_rfp.pdf
```

### Example 2) Selective Capture
```bash
python3 skills/rfp-time-attack-risk-scanner/scripts/run_scan.py \
  samples/public/demo_rfp.pdf \
  --capture-output-dir .artifacts/captures \
  --capture-request "capture tables on page 4"
```

### Example 3) Dummy Mode
```bash
python3 skills/rfp-time-attack-risk-scanner/scripts/run_scan.py \
  samples/public/demo_rfp.pdf \
  --dummy
```

## Environment Variables
- `UPSTAGE_API_KEY` (required)
- `RFP_MAX_FILE_SIZE_MB` (default: `50`)
- `GROUNDEDNESS_CHAT_FALLBACK`
- `RFP_SCANNER_DUMMY`

## Versioning
- Current version: `v1.0.0`
- Changelog: [CHANGELOG.md](CHANGELOG.md)
- Policy: [Semantic Versioning](https://semver.org)

## Guides
- AI auto-install prompts (KR): `docs/AI_AUTO_INSTALL_PROMPTS_KR.md`
- Codex/Claude Code guide (KR): `docs/PLATFORM_APPLY_GUIDE_KR.md`

## Quality Gate
```bash
python3 scripts/run_quality_gates.py
```

## Public Repository Policy
- No real client documents or sensitive output artifacts
- Only synthetic sample included: `samples/public/demo_rfp.pdf`

## Logo and Trademark Notice
- Upstage logos and trademarks belong to their respective owners.
- This repository includes the logo for integration/reference purposes only.
