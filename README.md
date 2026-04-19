# RFP Time-Attack & Risk Scanner

Public-ready skill package for analyzing Korean public procurement RFP documents with Upstage APIs.

## What Is Included
- Core scanner runtime (`rfp_scanner.py`)
- Skill bundle (`skills/rfp-time-attack-risk-scanner/`)
- Platform adapters (`platform_packages/`)
- Validation and quality-gate scripts (`scripts/`)
- Public synthetic sample (`samples/public/demo_rfp.pdf`)

## What Is Excluded
- Real customer/public-agency source documents
- Generated capture artifacts and bulk reports
- Large sample corpora used for internal experiments

## Quick Start
```bash
python3 -m pip install -r requirements.txt
UPSTAGE_API_KEY=... python3 skills/rfp-time-attack-risk-scanner/scripts/run_scan.py samples/public/demo_rfp.pdf
```

Dummy mode (no API call):
```bash
python3 skills/rfp-time-attack-risk-scanner/scripts/run_scan.py samples/public/demo_rfp.pdf --dummy
```

## Security Boundaries
- Input file access is restricted by bridge allowlist: `BRIDGE_ALLOWED_ROOTS`.
- Output artifacts are restricted by bridge output root: `BRIDGE_OUTPUT_ROOT`.
- Optional groundedness fallback is local-development only: `GROUNDEDNESS_CHAT_FALLBACK=1`.

## Quality Gates
```bash
python3 scripts/run_quality_gates.py
```

