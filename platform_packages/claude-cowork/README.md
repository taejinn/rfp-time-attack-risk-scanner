# Claude Cowork Registration Guide

## Bundle Source
- Canonical bundle: `skills/rfp-time-attack-risk-scanner/`
- Synced bundle: `platform_packages/claude-cowork/skills/rfp-time-attack-risk-scanner/`
- Sync command: `python3 scripts/sync_platform_skills.py`

## Bundle Contents
- `SKILL.md`
- `scripts/run_scan.py`
- `references/upstage-for-agents.md`
- `examples/example-prompts.md`
- `runtime/rfp_scanner.py`

## Registration Steps
1. Register the bundle folder in the Cowork workspace skill registry.
2. Ensure runtime shell can execute `python3 scripts/run_scan.py`.
3. Configure `UPSTAGE_API_KEY` in the worker environment.
4. Smoke prompt:
   - "Analyze this RFP and capture table on page 4"

## Required Environment
- Python 3.10+
- `requests`
- `UPSTAGE_API_KEY`
