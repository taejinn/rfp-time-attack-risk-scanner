#!/usr/bin/env python3
"""Sync canonical skill bundle into platform adapter bundles."""

from __future__ import annotations

import argparse
import hashlib
import shutil
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CANONICAL_DIR = ROOT / "skills" / "rfp-time-attack-risk-scanner"
CANONICAL_FILES = [
    "SKILL.md",
    "scripts/run_scan.py",
    "references/upstage-for-agents.md",
    "examples/example-prompts.md",
]
RUNTIME_SOURCE = ROOT / "rfp_scanner.py"

TARGET_BUNDLES = [
    ROOT / "platform_packages" / "codex" / "skill" / "rfp-time-attack-risk-scanner",
    ROOT / "platform_packages" / "claude" / "skills" / "rfp-time-attack-risk-scanner",
    ROOT / "platform_packages" / "claude-cowork" / "skills" / "rfp-time-attack-risk-scanner",
]


@dataclass
class Mismatch:
    path: Path
    reason: str


def sha256_path(path: Path) -> str:
    data = path.read_bytes()
    return hashlib.sha256(data).hexdigest()


def ensure_sources() -> None:
    if not CANONICAL_DIR.exists():
        raise FileNotFoundError(f"Canonical skill not found: {CANONICAL_DIR}")
    for rel in CANONICAL_FILES:
        source = CANONICAL_DIR / rel
        if not source.exists():
            raise FileNotFoundError(f"Missing canonical source file: {source}")
    if not RUNTIME_SOURCE.exists():
        raise FileNotFoundError(f"Missing runtime source file: {RUNTIME_SOURCE}")


def sync_runtime(target_dir: Path) -> None:
    runtime_dir = target_dir / "runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(RUNTIME_SOURCE, runtime_dir / "rfp_scanner.py")


def copy_bundle(target_dir: Path) -> None:
    target_dir.mkdir(parents=True, exist_ok=True)
    for rel in CANONICAL_FILES:
        source = CANONICAL_DIR / rel
        dest = target_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)
    sync_runtime(target_dir)


def collect_mismatches(target_dir: Path) -> list[Mismatch]:
    issues: list[Mismatch] = []
    for rel in CANONICAL_FILES:
        source = CANONICAL_DIR / rel
        dest = target_dir / rel
        if not dest.exists():
            issues.append(Mismatch(dest, "missing"))
            continue
        if sha256_path(source) != sha256_path(dest):
            issues.append(Mismatch(dest, "hash_mismatch"))

    runtime_dest = target_dir / "runtime" / "rfp_scanner.py"
    if not runtime_dest.exists():
        issues.append(Mismatch(runtime_dest, "missing"))
    elif sha256_path(RUNTIME_SOURCE) != sha256_path(runtime_dest):
        issues.append(Mismatch(runtime_dest, "hash_mismatch"))

    return issues


def sync_canonical_runtime() -> None:
    canonical_runtime = CANONICAL_DIR / "runtime"
    canonical_runtime.mkdir(parents=True, exist_ok=True)
    shutil.copy2(RUNTIME_SOURCE, canonical_runtime / "rfp_scanner.py")


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync canonical skill bundle to platform adapters")
    parser.add_argument("--check", action="store_true", help="Exit non-zero if any target differs")
    args = parser.parse_args()

    ensure_sources()
    sync_canonical_runtime()

    if args.check:
        mismatches: list[Mismatch] = []
        for target in TARGET_BUNDLES:
            mismatches.extend(collect_mismatches(target))
        if mismatches:
            print("mismatch targets:")
            for item in mismatches:
                print(f"- {item.path} ({item.reason})")
            return 1
        print("all platform bundles are synchronized")
        return 0

    for target in TARGET_BUNDLES:
        copy_bundle(target)
        print(f"synced bundle: {target}")

    print("sync completed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
