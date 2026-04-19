"""CLI entry point for the RFP Time-Attack & Risk Scanner."""

from __future__ import annotations

import argparse
import json
import logging
import os

from rfp_scanner import run_rfp_scanner


def build_cli() -> argparse.ArgumentParser:
    """Create CLI arguments for local and API execution modes."""
    parser = argparse.ArgumentParser(description="Run the RFP Time-Attack & Risk Scanner.")
    parser.add_argument("file_path", help="Path to input RFP file (.hwp, .hwpx, or .pdf)")
    parser.add_argument(
        "--capture-output-dir",
        default=None,
        help=(
            "Optional directory to save parse-element captures "
            "(table/problem-like block images with coordinates)."
        ),
    )
    parser.add_argument(
        "--capture-request",
        default=None,
        help=(
            "Optional user request text for selective capture "
            "(e.g., '평가 기준 표만 캡처')."
        ),
    )
    parser.add_argument(
        "--dummy",
        action="store_true",
        help="Run with built-in dummy output (no API calls).",
    )
    return parser


def main() -> int:
    """Execute the scanner and print a JSON result."""
    logging.basicConfig(level=logging.INFO)
    args = build_cli().parse_args()

    if args.dummy:
        os.environ["RFP_SCANNER_DUMMY"] = "1"

    try:
        result = run_rfp_scanner(
            args.file_path,
            capture_output_dir=args.capture_output_dir,
            capture_request=args.capture_request,
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    except Exception as exc:  # noqa: BLE001 - CLI should return structured errors.
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "message": str(exc),
        }
        print(json.dumps(error_payload, indent=2, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
