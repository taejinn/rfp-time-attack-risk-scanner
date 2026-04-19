#!/usr/bin/env python3
"""Fail if potential hardcoded Upstage API keys are found in source files."""

from __future__ import annotations

import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PATTERN = r"up_[A-Za-z0-9]{10,}"


def main() -> int:
    cmd = [
        "rg",
        "-n",
        "--hidden",
        "--glob",
        "!.git",
        "--glob",
        "!reports/**",
        "--glob",
        "!.artifacts/**",
        "--glob",
        "!scripts/scan_hardcoded_keys.py",
        PATTERN,
        str(ROOT),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)

    if result.returncode == 0 and result.stdout.strip():
        print("Hardcoded key scan failed. Potential key-like tokens found:")
        print(result.stdout.strip())
        return 1

    if result.returncode not in (0, 1):
        stderr = result.stderr.strip()
        print(f"Hardcoded key scan failed to run rg (code={result.returncode}): {stderr}")
        return result.returncode

    print("Hardcoded key scan passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
