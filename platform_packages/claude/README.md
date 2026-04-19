# Claude / Claude Code Registration Guide

## Bundle Source
- Canonical bundle: `skills/rfp-time-attack-risk-scanner/`
- Synced bundle: `platform_packages/claude/skills/rfp-time-attack-risk-scanner/`
- Sync command: `python3 scripts/sync_platform_skills.py`

## Bundle Contents
- `SKILL.md`
- `scripts/run_scan.py`
- `references/upstage-for-agents.md`
- `examples/example-prompts.md`
- `runtime/rfp_scanner.py`

## Claude Code
1. Add the bundle directory under your Claude Code skills path.
2. Ensure `UPSTAGE_API_KEY` is configured.
3. Verify with `/skills` and run a prompt:
   - "Use skill rfp-time-attack-risk-scanner. 4페이지 표만 캡처해줘"

## Claude (Web / Project)
1. Use the same bundle files in your project workspace.
2. Confirm tool access to run `python3 scripts/run_scan.py <file_path>` from skill directory.
3. Keep `runtime/rfp_scanner.py` bundled for portable execution.

## Required Environment
- Python 3.10+
- `requests`
- `UPSTAGE_API_KEY`
