# Codex Registration Guide

## Bundle Source
- Canonical bundle: `skills/rfp-time-attack-risk-scanner/`
- Synced bundle: `platform_packages/codex/skill/rfp-time-attack-risk-scanner/`
- Sync command: `python3 scripts/sync_platform_skills.py`

## Bundle Contents
- `SKILL.md`
- `scripts/run_scan.py`
- `references/upstage-for-agents.md`
- `examples/example-prompts.md`
- `runtime/rfp_scanner.py`

## Install Steps
1. Ensure `UPSTAGE_API_KEY` is configured in runtime environment.
2. Place the bundle folder under the Codex skills directory.
3. Trigger with prompts such as:
   - "RFP 문서 리스크 요약해줘"
   - "4페이지 표만 캡처해줘"

## Required Environment
- Python 3.10+
- `requests`
- `UPSTAGE_API_KEY`

## Smoke Prompt
- "Use skill rfp-time-attack-risk-scanner and scan samples/public/demo_rfp.pdf"
