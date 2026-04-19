#!/usr/bin/env python3
"""Validate local file-path and file-size policy in rfp_scanner."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import rfp_scanner  # noqa: E402


def assert_true(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def run() -> None:
    with tempfile.TemporaryDirectory(prefix="rfp_file_policy_") as tmp:
        tmp_dir = Path(tmp)
        small_pdf = tmp_dir / "small.pdf"
        large_pdf = tmp_dir / "large.pdf"
        wrong_ext = tmp_dir / "wrong.txt"

        small_pdf.write_bytes(b"%PDF-1.4\n% demo\n")
        large_pdf.write_bytes(b"%PDF-1.4\n" + (b"A" * (2 * 1024 * 1024)))
        wrong_ext.write_text("not a supported document", encoding="utf-8")

        # 1) valid small PDF should pass
        old = os.environ.get(rfp_scanner.MAX_FILE_SIZE_ENV)
        os.environ[rfp_scanner.MAX_FILE_SIZE_ENV] = "5"
        try:
            resolved = rfp_scanner._validate_file_path(str(small_pdf))
            assert_true(resolved == small_pdf, "Expected small PDF path to pass validation")
        finally:
            if old is None:
                os.environ.pop(rfp_scanner.MAX_FILE_SIZE_ENV, None)
            else:
                os.environ[rfp_scanner.MAX_FILE_SIZE_ENV] = old

        # 2) unsupported extension should fail
        try:
            rfp_scanner._validate_file_path(str(wrong_ext))
            raise AssertionError("Expected unsupported extension to fail")
        except ValueError as exc:
            assert_true("Unsupported file format" in str(exc), "Extension error message mismatch")

        # 3) oversize file should fail with clear message
        old = os.environ.get(rfp_scanner.MAX_FILE_SIZE_ENV)
        os.environ[rfp_scanner.MAX_FILE_SIZE_ENV] = "1"
        try:
            try:
                rfp_scanner._validate_file_path(str(large_pdf))
                raise AssertionError("Expected oversize file to fail")
            except ValueError as exc:
                message = str(exc)
                assert_true("too large" in message, "Expected size-limit message")
                assert_true("Current size" in message and "limit" in message, "Expected detailed size context")
        finally:
            if old is None:
                os.environ.pop(rfp_scanner.MAX_FILE_SIZE_ENV, None)
            else:
                os.environ[rfp_scanner.MAX_FILE_SIZE_ENV] = old


if __name__ == "__main__":
    run()
    print("File validation policy check passed.")
