# Platform Packages

이 디렉터리는 `RFP Time-Attack & Risk Scanner`를 여러 에이전트 플랫폼에 등록하기 위한 독립 번들을 제공합니다.

## Canonical Skill (Single Source of Truth)
- Canonical bundle path: `skills/rfp-time-attack-risk-scanner/`
- 플랫폼 어댑터는 canonical 번들을 폴더 단위 동기화하여 사용합니다.
- 동기화 명령:
  - `python3 scripts/sync_platform_skills.py`
  - 검증만 수행: `python3 scripts/sync_platform_skills.py --check`

## Platform Bundles

### 1) Codex
- Bundle path: `codex/skill/rfp-time-attack-risk-scanner/`
- Registration guide: `codex/README.md`

### 2) Claude Code / Claude
- Bundle path: `claude/skills/rfp-time-attack-risk-scanner/`
- Registration guide: `claude/README.md`

### 3) Claude Cowork
- Bundle path: `claude-cowork/skills/rfp-time-attack-risk-scanner/`
- Registration guide: `claude-cowork/README.md`

### 4) ChatGPT (Custom GPT + Actions)
- API contract: `chatgpt/openapi.yaml`
- Bridge/API guide: `chatgpt/README.md`
- Bridge endpoint spec: `chatgpt/bridge_spec.md`
- Bridge server: `chatgpt/bridge_server/`
- Contract examples: `chatgpt/examples/`

## Quality Gates
- Run all gates:
  - `python3 scripts/skill_spec_lint.py`
  - `python3 scripts/validate_groundedness_policy.py`
  - `python3 scripts/validate_file_validation_policy.py`
  - `python3 scripts/scan_hardcoded_keys.py`
  - `python3 scripts/scan_absolute_paths.py`
  - `python3 scripts/check_large_files.py`
  - `python3 scripts/sync_platform_skills.py --check`
  - `python3 scripts/validate_chatgpt_contract.py`
  - `python3 scripts/run_platform_smoke.py`

## Eval-first
- 시나리오 정의: `tests/evals/skill_eval_scenarios.json`
- 실행 스크립트: `scripts/run_skill_eval.py`
- 결과 리포트: `.artifacts/skill_eval_runs/<run_id>/`

## Production Promotion Checklist
- Staging bulk validation (20 docs):
  - `UPSTAGE_API_KEY=... python3 tests/run_bulk_usecase_tests.py --max-docs 20`
- Hardcoded key scan:
  - `python3 scripts/scan_hardcoded_keys.py`
- ChatGPT Actions E2E:
  - Import `platform_packages/chatgpt/openapi.yaml` and verify `/scan`, `/capture/selective`

## Common Requirements
- Python 3.10+
- `requests`, `PyYAML`, `fastapi`, `uvicorn`
- required env: `UPSTAGE_API_KEY`
