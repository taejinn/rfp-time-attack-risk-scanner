"""Low-cost batch runner for RFP scanner (default: 20 files)."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from rfp_scanner import run_rfp_scanner


ROOT = Path(__file__).resolve().parent


def build_cli() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run RFP scanner on a small file set to control API cost."
    )
    parser.add_argument(
        "--source-dir",
        default=str(ROOT / "samples" / "hwp_bulk"),
        help="Directory containing .hwp files.",
    )
    parser.add_argument(
        "--manifest",
        default=str(ROOT / "samples" / "hwp_bulk_manifest_small_20.txt"),
        help="Optional file list (one filename per line).",
    )
    parser.add_argument(
        "--max-files",
        type=int,
        default=20,
        help="Maximum number of files to process.",
    )
    parser.add_argument(
        "--sleep-sec",
        type=float,
        default=0.8,
        help="Sleep between API calls to reduce rate-limit failures.",
    )
    parser.add_argument(
        "--results-file",
        default=str(ROOT / "samples" / "hwp_bulk_results_lite.jsonl"),
        help="Path for per-file results.",
    )
    parser.add_argument(
        "--summary-file",
        default=str(ROOT / "samples" / "hwp_bulk_summary_lite.json"),
        help="Path for summary JSON.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show selected files only.",
    )
    return parser


def _select_files(source_dir: Path, manifest_path: Path, max_files: int) -> list[Path]:
    if manifest_path.exists():
        names = [
            line.strip()
            for line in manifest_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        selected: list[Path] = []
        for name in names:
            candidate = source_dir / name
            if candidate.exists() and candidate.suffix.lower() == ".hwp":
                selected.append(candidate)
        if selected:
            return selected[:max_files]

    files = sorted(
        (p for p in source_dir.glob("*.hwp") if p.is_file()),
        key=lambda p: (p.stat().st_size, p.name),
    )
    return files[:max_files]


def main() -> None:
    args = build_cli().parse_args()
    source_dir = Path(args.source_dir)
    manifest_path = Path(args.manifest)
    results_file = Path(args.results_file)
    summary_file = Path(args.summary_file)

    selected = _select_files(source_dir, manifest_path, args.max_files)
    if not selected:
        raise RuntimeError("No input files selected. Check source directory/manifest.")

    print(f"selected_files={len(selected)}")
    for p in selected:
        print(p.name)

    if args.dry_run:
        return

    rows: list[dict] = []
    ok = 0
    fail = 0
    for idx, path in enumerate(selected, start=1):
        started = time.time()
        try:
            result = run_rfp_scanner(str(path))
            row = {
                "file": path.name,
                "status": "ok",
                "elapsed_sec": round(time.time() - started, 3),
                "result": result,
            }
            ok += 1
        except Exception as exc:  # noqa: BLE001
            row = {
                "file": path.name,
                "status": "error",
                "elapsed_sec": round(time.time() - started, 3),
                "error": f"{type(exc).__name__}: {exc}",
            }
            fail += 1
        rows.append(row)
        print(f"[{idx}/{len(selected)}] {row['status']} {path.name} ({row['elapsed_sec']}s)")
        time.sleep(max(args.sleep_sec, 0.0))

    results_file.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
        encoding="utf-8",
    )

    summary = {
        "total_processed": len(rows),
        "status": {"ok": ok, "error": fail},
        "results_file": str(results_file),
    }
    summary_file.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
