#!/usr/bin/env python3
"""Deterministic wrapper for running the RFP scanner skill."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
RUNTIME_DIR = SKILL_DIR / "runtime"
if RUNTIME_DIR.exists() and str(RUNTIME_DIR) not in sys.path:
    sys.path.insert(0, str(RUNTIME_DIR))


def _find_repo_root(start: Path) -> Path | None:
    for candidate in [start, *start.parents]:
        if (candidate / "rfp_scanner.py").exists():
            return candidate
    return None


repo_root = _find_repo_root(SKILL_DIR)
if repo_root and str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from rfp_scanner import run_rfp_scanner  # noqa: E402


def build_cli() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run RFP scanner via skill wrapper")
    parser.add_argument("file_path", help="Input .hwp/.hwpx/.pdf path")
    parser.add_argument("--capture-output-dir", default=None, help="Optional capture output directory")
    parser.add_argument("--capture-request", default=None, help="Optional selective capture request")
    parser.add_argument("--dummy", action="store_true", help="Run with built-in dummy output")
    return parser


def main() -> int:
    args = build_cli().parse_args()

    if args.dummy:
        os.environ["RFP_SCANNER_DUMMY"] = "1"

    try:
        result = run_rfp_scanner(
            file_path=args.file_path,
            capture_output_dir=args.capture_output_dir,
            capture_request=args.capture_request,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:  # noqa: BLE001
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "message": str(exc),
        }
        print(json.dumps(error_payload, ensure_ascii=False, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
