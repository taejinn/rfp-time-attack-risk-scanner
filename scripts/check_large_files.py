#!/usr/bin/env python3
"""Fail if repository files exceed the public release size threshold."""

from __future__ import annotations

import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MAX_SIZE_MB_ENV = "PUBLIC_MAX_FILE_SIZE_MB"
DEFAULT_MAX_SIZE_MB = 5


def _max_size_bytes() -> int:
    raw = os.getenv(MAX_SIZE_MB_ENV, str(DEFAULT_MAX_SIZE_MB)).strip()
    try:
        size_mb = int(raw)
    except ValueError as exc:
        raise ValueError(f"Invalid {MAX_SIZE_MB_ENV} value `{raw}`. Use an integer.") from exc
    if size_mb <= 0:
        raise ValueError(f"{MAX_SIZE_MB_ENV} must be greater than 0.")
    return size_mb * 1024 * 1024


def _skip(path: Path) -> bool:
    parts = set(path.parts)
    return bool(
        ".git" in parts
        or "__pycache__" in parts
        or ".pytest_cache" in parts
        or ".artifacts" in parts
    )


def main() -> int:
    limit_bytes = _max_size_bytes()
    offenders: list[tuple[Path, int]] = []

    for path in ROOT.rglob("*"):
        if _skip(path) or not path.is_file():
            continue
        size = path.stat().st_size
        if size > limit_bytes:
            offenders.append((path, size))

    if offenders:
        print("Large-file gate failed:")
        for file_path, size in sorted(offenders):
            size_mb = size / (1024 * 1024)
            print(f"- {file_path}: {size_mb:.2f}MB")
        print(f"Limit: {limit_bytes / (1024 * 1024):.0f}MB (no allowlist)")
        return 1

    print(f"Large-file gate passed (limit={limit_bytes / (1024 * 1024):.0f}MB).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

