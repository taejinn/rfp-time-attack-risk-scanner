#!/usr/bin/env python3
"""Bulk selective-capture test harness for rfp_scanner.

Ownership scope: tests/.artifacts artifacts only.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
REPORTS_DIR = ROOT_DIR / ".artifacts"
TESTS_DIR = ROOT_DIR / "tests"

if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from rfp_scanner import (  # noqa: E402
    DEFAULT_CAPTURE_CATEGORIES,
    _validate_file_path,
    extract_element_captures,
    parse_document_payload,
    select_capture_block_ids,
)


@dataclass
class RetryResult:
    value: Any
    attempts: int
    retries_used: int


RETRYABLE_HINTS = (
    "429",
    "rate",
    "timeout",
    "tempor",
    "connection",
    "502",
    "503",
    "504",
    "gateway",
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def should_retry_error(exc: Exception) -> bool:
    text = str(exc).lower()
    return any(hint in text for hint in RETRYABLE_HINTS)


def call_with_retry(
    fn,
    *,
    retry_max: int,
    retry_base_sec: float,
    jitter_sec: float,
    **kwargs,
) -> RetryResult:
    attempts = 0
    while True:
        attempts += 1
        try:
            return RetryResult(
                value=fn(**kwargs),
                attempts=attempts,
                retries_used=max(0, attempts - 1),
            )
        except Exception as exc:  # noqa: BLE001
            if attempts > retry_max + 1 or not should_retry_error(exc):
                raise
            delay = retry_base_sec * (2 ** (attempts - 1))
            delay += random.uniform(0.0, max(0.0, jitter_sec))
            time.sleep(delay)


def load_use_case_matrix(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Use-case matrix must be a JSON object.")
    use_cases = payload.get("use_cases")
    if not isinstance(use_cases, list) or not use_cases:
        raise ValueError("use_cases must be a non-empty array.")
    for idx, case in enumerate(use_cases):
        if not isinstance(case, dict):
            raise ValueError(f"use_cases[{idx}] must be an object.")
        if not isinstance(case.get("id"), str) or not case["id"].strip():
            raise ValueError(f"use_cases[{idx}].id is required.")
        if not isinstance(case.get("prompt"), str) or not case["prompt"].strip():
            raise ValueError(f"use_cases[{idx}].prompt is required.")
    return payload


def resolve_sample_files(
    matrix: dict[str, Any],
    *,
    sample_files_arg: str | None,
    samples_dir: Path,
    max_docs: int,
) -> list[Path]:
    chosen: list[Path] = []

    if sample_files_arg:
        for raw in sample_files_arg.split(","):
            text = raw.strip()
            if not text:
                continue
            path = Path(text)
            if not path.is_absolute():
                path = (ROOT_DIR / text).resolve()
            if path.exists() and path.is_file():
                chosen.append(path)
    else:
        for raw in matrix.get("default_sample_files", []):
            if not isinstance(raw, str):
                continue
            path = Path(raw)
            if not path.is_absolute():
                path = (ROOT_DIR / raw).resolve()
            if path.exists() and path.is_file():
                chosen.append(path)

    # Fill from samples directory if defaults are insufficient.
    if len(chosen) < max_docs:
        ext_candidates = sorted(samples_dir.glob("*.hwp")) + sorted(samples_dir.glob("*.pdf"))
        for candidate in ext_candidates:
            if candidate not in chosen:
                chosen.append(candidate.resolve())
            if len(chosen) >= max_docs:
                break

    return chosen[:max_docs]


def evaluate_expectations(
    *,
    capture_result: dict[str, Any],
    expect: dict[str, Any],
    error: str | None,
) -> tuple[bool, list[str]]:
    mismatches: list[str] = []

    no_error_expected = bool(expect.get("no_error", True))
    if error:
        if no_error_expected:
            mismatches.append(f"Unexpected error: {error}")
        return (len(mismatches) == 0), mismatches

    captures = capture_result.get("captures")
    capture_list = captures if isinstance(captures, list) else []
    capture_count = int(capture_result.get("capture_count", 0) or 0)
    categories = {str(item.get("category")) for item in capture_list if isinstance(item, dict)}
    pages = {
        int(item.get("page"))
        for item in capture_list
        if isinstance(item, dict) and isinstance(item.get("page"), int)
    }

    if bool(expect.get("require_empty")) and capture_count != 0:
        mismatches.append(f"Expected empty capture, got capture_count={capture_count}")

    if bool(expect.get("require_non_empty")) and capture_count == 0:
        mismatches.append("Expected non-empty capture but got 0 results")

    min_capture_count = expect.get("min_capture_count")
    if isinstance(min_capture_count, int) and capture_count < min_capture_count:
        mismatches.append(
            f"Expected capture_count >= {min_capture_count}, got {capture_count}"
        )

    max_capture_count = expect.get("max_capture_count")
    if isinstance(max_capture_count, int) and capture_count > max_capture_count:
        mismatches.append(
            f"Expected capture_count <= {max_capture_count}, got {capture_count}"
        )

    if bool(expect.get("table_only")) and capture_count > 0:
        non_table = sorted(category for category in categories if category != "table")
        if non_table:
            mismatches.append(f"Expected table-only captures, found categories={non_table}")

    categories_any = expect.get("categories_any")
    if isinstance(categories_any, list) and capture_count > 0:
        expected = {str(item) for item in categories_any}
        if categories.isdisjoint(expected):
            mismatches.append(
                "Expected at least one category in "
                f"{sorted(expected)}, got {sorted(categories)}"
            )

    categories_all = expect.get("categories_all")
    if isinstance(categories_all, list) and capture_count > 0:
        expected = {str(item) for item in categories_all}
        missing = sorted(expected - categories)
        if missing:
            mismatches.append(
                f"Expected categories include {missing}, got {sorted(categories)}"
            )

    pages_any = expect.get("pages_any")
    if isinstance(pages_any, list) and capture_count > 0:
        expected_pages = {int(item) for item in pages_any if isinstance(item, int)}
        if expected_pages and pages.isdisjoint(expected_pages):
            mismatches.append(
                f"Expected at least one page in {sorted(expected_pages)}, got {sorted(pages)}"
            )

    pages_all = expect.get("pages_all")
    if isinstance(pages_all, list) and capture_count > 0:
        expected_pages = {int(item) for item in pages_all if isinstance(item, int)}
        missing_pages = sorted(expected_pages - pages)
        if missing_pages:
            mismatches.append(
                f"Expected pages include {missing_pages}, got {sorted(pages)}"
            )

    selection = capture_result.get("selection")
    strategy = ""
    if isinstance(selection, dict):
        strategy = str(selection.get("strategy", ""))
    strategy_contains = expect.get("selection_strategy_contains")
    if isinstance(strategy_contains, list):
        for token in strategy_contains:
            if str(token) not in strategy:
                mismatches.append(
                    f"Expected strategy to contain '{token}', got '{strategy}'"
                )

    return (len(mismatches) == 0), mismatches


def build_report_markdown(
    *,
    summary: dict[str, Any],
    mismatches: list[dict[str, Any]],
    jsonl_path: Path,
    summary_json_path: Path,
) -> str:
    lines: list[str] = []
    lines.append("# Bulk Use-Case Test Report")
    lines.append("")
    lines.append(f"- Run ID: `{summary['run_id']}`")
    lines.append(f"- Timestamp (UTC): `{summary['timestamp_utc']}`")
    lines.append(f"- Mode: `{summary['mode']}`")
    lines.append(f"- Live API run: `{summary['live_api_run']}`")
    lines.append(f"- Dry run: `{summary['dry_run']}`")
    lines.append(f"- API key present: `{summary['api_key_present']}`")
    lines.append("")
    lines.append("## Scope")
    lines.append("")
    lines.append(f"- Documents: `{summary['documents_tested']}`")
    lines.append(f"- Use cases per document: `{summary['use_cases']}`")
    lines.append(f"- Planned runs: `{summary['planned_runs']}`")
    lines.append(f"- Executed runs: `{summary['executed_runs']}`")
    lines.append("")
    lines.append("## Result Stats")
    lines.append("")
    lines.append(f"- PASS: `{summary['pass_runs']}`")
    lines.append(f"- FAIL: `{summary['fail_runs']}`")
    lines.append(f"- ERROR: `{summary['error_runs']}`")
    lines.append(f"- DRY_RUN: `{summary['dry_run_runs']}`")
    lines.append(f"- Total retries used: `{summary['total_retries_used']}`")
    lines.append("")
    lines.append("## Notable Mismatches")
    lines.append("")

    if not mismatches:
        lines.append("- No mismatches recorded.")
    else:
        for item in mismatches[:20]:
            lines.append(
                "- "
                f"[{item['status']}] `{item['doc_name']}` / `{item['use_case_id']}`: "
                f"{'; '.join(item['mismatches'])}"
            )

    lines.append("")
    lines.append("## Artifacts")
    lines.append("")
    lines.append(f"- JSONL: `{jsonl_path}`")
    lines.append(f"- Summary JSON: `{summary_json_path}`")
    lines.append("")
    return "\n".join(lines).strip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Run bulk selective-capture tests.")
    parser.add_argument(
        "--use-cases",
        default=str(TESTS_DIR / "use_cases_capture.json"),
        help="Path to use-case matrix JSON",
    )
    parser.add_argument(
        "--samples-dir",
        default=str(ROOT_DIR / "samples" / "public"),
        help="Directory containing sample HWP/HWPX/PDF files",
    )
    parser.add_argument(
        "--sample-files",
        default="",
        help="Comma-separated sample file list (relative to project root or absolute)",
    )
    parser.add_argument("--max-docs", type=int, default=3, help="Max documents to run")
    parser.add_argument(
        "--max-use-cases",
        type=int,
        default=0,
        help="Limit number of use cases (0 means all)",
    )
    parser.add_argument(
        "--output-dir",
        default="",
        help="Output directory for run artifacts (default: .artifacts/bulk_usecase_runs/<run_id>)",
    )
    parser.add_argument(
        "--report-path",
        default=str(REPORTS_DIR / "bulk_usecase_test_report.md"),
        help="Final markdown report path",
    )
    parser.add_argument(
        "--retry-max",
        type=int,
        default=2,
        help="Max retries per API step on retryable errors",
    )
    parser.add_argument(
        "--retry-base-sec",
        type=float,
        default=1.5,
        help="Exponential backoff base seconds",
    )
    parser.add_argument(
        "--retry-jitter-sec",
        type=float,
        default=0.5,
        help="Random jitter seconds added to backoff",
    )
    parser.add_argument(
        "--sleep-sec",
        type=float,
        default=0.25,
        help="Inter-request sleep to control burst load",
    )
    parser.add_argument(
        "--continue-on-error",
        action="store_true",
        default=True,
        help="Continue after errors (default true)",
    )
    parser.add_argument(
        "--force-dry-run",
        action="store_true",
        help="Force dry-run even when API key is present",
    )

    args = parser.parse_args()

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    timestamp = utc_now_iso()

    use_case_path = Path(args.use_cases).expanduser().resolve()
    samples_dir = Path(args.samples_dir).expanduser().resolve()
    report_path = Path(args.report_path).expanduser().resolve()

    matrix = load_use_case_matrix(use_case_path)
    use_cases = matrix["use_cases"]
    if args.max_use_cases > 0:
        use_cases = use_cases[: args.max_use_cases]

    sample_files = resolve_sample_files(
        matrix,
        sample_files_arg=args.sample_files,
        samples_dir=samples_dir,
        max_docs=max(1, args.max_docs),
    )
    if not sample_files:
        raise ValueError("No sample files found for execution.")

    api_key = os.getenv("UPSTAGE_API_KEY", "").strip()
    api_key_present = bool(api_key)
    dry_run = args.force_dry_run or not api_key_present

    if args.output_dir:
        output_dir = Path(args.output_dir).expanduser().resolve()
    else:
        output_dir = (REPORTS_DIR / "bulk_usecase_runs" / run_id).resolve()

    output_dir.mkdir(parents=True, exist_ok=True)
    capture_root = output_dir / "captures"
    capture_root.mkdir(parents=True, exist_ok=True)

    jsonl_path = output_dir / "results.jsonl"
    summary_json_path = output_dir / "summary.json"

    total_retries_used = 0
    pass_runs = 0
    fail_runs = 0
    error_runs = 0
    dry_run_runs = 0
    executed_runs = 0
    mismatches: list[dict[str, Any]] = []

    with jsonl_path.open("w", encoding="utf-8") as fp:
        for doc_path in sample_files:
            validated_file = _validate_file_path(str(doc_path))

            payload = None
            used_categories: list[str] = []
            parse_error: str | None = None
            parse_attempts = 0
            parse_retries_used = 0

            if not dry_run:
                try:
                    parse_retry = call_with_retry(
                        parse_document_payload,
                        retry_max=args.retry_max,
                        retry_base_sec=args.retry_base_sec,
                        jitter_sec=args.retry_jitter_sec,
                        file_path=validated_file,
                        upstage_api_key=api_key,
                        base64_categories=DEFAULT_CAPTURE_CATEGORIES,
                    )
                    payload = parse_retry.value[0]
                    used_categories = list(parse_retry.value[1])
                    parse_attempts = parse_retry.attempts
                    parse_retries_used = parse_retry.retries_used
                    total_retries_used += parse_retry.retries_used
                except Exception as exc:  # noqa: BLE001
                    parse_error = str(exc)

            for case in use_cases:
                use_case_id = str(case["id"])
                prompt = str(case["prompt"])
                expect = case.get("expect") if isinstance(case.get("expect"), dict) else {}
                tags = case.get("tags") if isinstance(case.get("tags"), list) else []

                started = time.perf_counter()
                record: dict[str, Any] = {
                    "run_id": run_id,
                    "timestamp_utc": timestamp,
                    "doc_name": validated_file.name,
                    "doc_path": str(validated_file),
                    "use_case_id": use_case_id,
                    "prompt": prompt,
                    "tags": tags,
                    "expect": expect,
                    "dry_run": dry_run,
                    "api_key_present": api_key_present,
                    "parse_attempts": parse_attempts,
                    "parse_retries_used": parse_retries_used,
                }

                if dry_run:
                    record.update(
                        {
                            "status": "DRY_RUN",
                            "pass": None,
                            "error": None,
                            "mismatches": [],
                            "capture_count": None,
                            "capture_categories": [],
                            "capture_pages": [],
                            "selection_strategy": "",
                            "selected_block_ids": [],
                            "elapsed_sec": round(time.perf_counter() - started, 4),
                        }
                    )
                    dry_run_runs += 1
                    fp.write(json.dumps(record, ensure_ascii=False) + "\n")
                    continue

                if parse_error or payload is None:
                    record.update(
                        {
                            "status": "ERROR",
                            "pass": False,
                            "error": f"Parse failed before case execution: {parse_error}",
                            "mismatches": ["Parse stage failed"],
                            "capture_count": 0,
                            "capture_categories": [],
                            "capture_pages": [],
                            "selection_strategy": "",
                            "selected_block_ids": [],
                            "elapsed_sec": round(time.perf_counter() - started, 4),
                        }
                    )
                    error_runs += 1
                    mismatches.append(record)
                    fp.write(json.dumps(record, ensure_ascii=False) + "\n")
                    if not args.continue_on_error:
                        break
                    continue

                case_error: str | None = None
                capture_result: dict[str, Any] = {}
                case_attempts = 0
                case_retries_used = 0

                try:
                    select_retry = call_with_retry(
                        select_capture_block_ids,
                        retry_max=args.retry_max,
                        retry_base_sec=args.retry_base_sec,
                        jitter_sec=args.retry_jitter_sec,
                        payload=payload,
                        categories=DEFAULT_CAPTURE_CATEGORIES,
                        capture_request=prompt,
                        upstage_api_key=api_key,
                    )
                    selection = select_retry.value
                    case_attempts += select_retry.attempts
                    case_retries_used += select_retry.retries_used
                    total_retries_used += select_retry.retries_used

                    selected_block_ids = set(selection.get("selected_block_ids", []))
                    case_capture_dir = capture_root / validated_file.stem / use_case_id
                    capture_result = extract_element_captures(
                        payload=payload,
                        source_file=validated_file,
                        output_dir=case_capture_dir,
                        categories=DEFAULT_CAPTURE_CATEGORIES,
                        text_pattern=None,
                        used_categories=used_categories,
                        selected_block_ids=selected_block_ids,
                        selection_metadata=selection,
                    )
                except Exception as exc:  # noqa: BLE001
                    case_error = str(exc)

                case_pass, case_mismatches = evaluate_expectations(
                    capture_result=capture_result,
                    expect=expect,
                    error=case_error,
                )

                captures = capture_result.get("captures")
                capture_list = captures if isinstance(captures, list) else []
                categories = sorted(
                    {str(item.get("category")) for item in capture_list if isinstance(item, dict)}
                )
                pages = sorted(
                    {
                        int(item.get("page"))
                        for item in capture_list
                        if isinstance(item, dict) and isinstance(item.get("page"), int)
                    }
                )
                selection = capture_result.get("selection")
                strategy = ""
                selected_ids: list[str] = []
                if isinstance(selection, dict):
                    strategy = str(selection.get("strategy", ""))
                    selected_raw = selection.get("selected_block_ids")
                    if isinstance(selected_raw, list):
                        selected_ids = [str(item) for item in selected_raw]

                status = "PASS"
                if case_error:
                    status = "ERROR"
                elif not case_pass:
                    status = "FAIL"

                if status == "PASS":
                    pass_runs += 1
                elif status == "FAIL":
                    fail_runs += 1
                    mismatches.append(
                        {
                            "status": status,
                            "doc_name": validated_file.name,
                            "use_case_id": use_case_id,
                            "mismatches": case_mismatches,
                        }
                    )
                else:
                    error_runs += 1
                    mismatches.append(
                        {
                            "status": status,
                            "doc_name": validated_file.name,
                            "use_case_id": use_case_id,
                            "mismatches": case_mismatches or [case_error or "Unknown error"],
                        }
                    )

                executed_runs += 1
                record.update(
                    {
                        "status": status,
                        "pass": case_pass,
                        "error": case_error,
                        "mismatches": case_mismatches,
                        "capture_count": int(capture_result.get("capture_count", 0) or 0),
                        "capture_categories": categories,
                        "capture_pages": pages,
                        "selection_strategy": strategy,
                        "selected_block_ids": selected_ids,
                        "case_attempts": case_attempts,
                        "case_retries_used": case_retries_used,
                        "captures_json": capture_result.get("captures_json"),
                        "captures_markdown": capture_result.get("captures_markdown"),
                        "elapsed_sec": round(time.perf_counter() - started, 4),
                    }
                )
                fp.write(json.dumps(record, ensure_ascii=False) + "\n")

                if args.sleep_sec > 0:
                    time.sleep(args.sleep_sec)

                if status == "ERROR" and not args.continue_on_error:
                    break

    planned_runs = len(sample_files) * len(use_cases)
    summary = {
        "run_id": run_id,
        "timestamp_utc": timestamp,
        "mode": "capture_flow",
        "dry_run": dry_run,
        "live_api_run": not dry_run,
        "api_key_present": api_key_present,
        "documents_tested": len(sample_files),
        "use_cases": len(use_cases),
        "planned_runs": planned_runs,
        "executed_runs": executed_runs,
        "pass_runs": pass_runs,
        "fail_runs": fail_runs,
        "error_runs": error_runs,
        "dry_run_runs": dry_run_runs,
        "total_retries_used": total_retries_used,
        "sample_files": [str(path) for path in sample_files],
        "use_case_file": str(use_case_path),
        "results_jsonl": str(jsonl_path),
    }

    summary_json_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_md = build_report_markdown(
        summary=summary,
        mismatches=mismatches,
        jsonl_path=jsonl_path,
        summary_json_path=summary_json_path,
    )
    report_path.write_text(report_md, encoding="utf-8")

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Report written: {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
