#!/usr/bin/env python3
"""Fail when user-specific absolute paths are found in repository text files."""

from __future__ import annotations

import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PATTERN = r"/Users/|[A-Za-z]:\\\\Users\\\\"


def main() -> int:
    cmd = [
        "rg",
        "-n",
        "-I",
        "--hidden",
        "--glob",
        "!.git",
        "--glob",
        "!.artifacts/**",
        "--glob",
        "!reports/**",
        "--glob",
        "!scripts/scan_absolute_paths.py",
        "--glob",
        "!scripts/skill_spec_lint.py",
        PATTERN,
        str(ROOT),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)

    if result.returncode == 0 and result.stdout.strip():
        print("Absolute-path scan failed. Found user-specific absolute path tokens:")
        print(result.stdout.strip())
        return 1

    if result.returncode not in (0, 1):
        stderr = result.stderr.strip()
        print(f"Absolute-path scan failed to run rg (code={result.returncode}): {stderr}")
        return result.returncode

    print("Absolute-path scan passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
