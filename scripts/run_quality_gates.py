#!/usr/bin/env python3
"""Run all local quality gates for skill packaging readiness."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BASE_COMMANDS = [
    ["python3", str(ROOT / "scripts" / "sync_platform_skills.py"), "--check"],
    ["python3", str(ROOT / "scripts" / "skill_spec_lint.py")],
    ["python3", str(ROOT / "scripts" / "validate_groundedness_policy.py")],
    ["python3", str(ROOT / "scripts" / "validate_file_validation_policy.py")],
    ["python3", str(ROOT / "scripts" / "scan_hardcoded_keys.py")],
    ["python3", str(ROOT / "scripts" / "scan_absolute_paths.py")],
    ["python3", str(ROOT / "scripts" / "check_large_files.py")],
    ["python3", str(ROOT / "scripts" / "validate_chatgpt_contract.py")],
    ["python3", str(ROOT / "scripts" / "run_platform_smoke.py")],
]


def run(cmd: list[str]) -> int:
    print("$", " ".join(cmd))
    completed = subprocess.run(cmd, check=False)
    return completed.returncode


def main() -> int:
    for cmd in BASE_COMMANDS:
        code = run(cmd)
        if code != 0:
            return code

    if os.getenv("UPSTAGE_API_KEY", "").strip():
        eval_cmd = ["python3", str(ROOT / "scripts" / "run_skill_eval.py")]
        code = run(eval_cmd)
        if code != 0:
            return code
    else:
        print("# skipped: run_skill_eval.py (UPSTAGE_API_KEY not set)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
