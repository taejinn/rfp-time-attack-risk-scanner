#!/usr/bin/env python3
"""Run baseline-vs-skill evaluation scenarios for skill quality gating."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rfp_scanner import (
    DEFAULT_CAPTURE_CATEGORIES,
    _extract_capture_candidates,
    _select_capture_block_ids_by_keywords,
    _validate_file_path,
    extract_element_captures,
    extract_risk_factors,
    parse_document_payload,
    run_rfp_scanner,
    select_capture_block_ids,
)


DEFAULT_SCENARIOS = ROOT / "tests" / "evals" / "skill_eval_scenarios.json"
DEFAULT_OUT_BASE = ROOT / ".artifacts" / "skill_eval_runs"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_scenarios(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    scenarios = payload.get("scenarios")
    if not isinstance(scenarios, list) or not scenarios:
        raise ValueError("scenarios must be a non-empty array")
    return scenarios


def evaluate_capture(capture_result: dict[str, Any], expect: dict[str, Any]) -> tuple[bool, list[str]]:
    issues: list[str] = []
    captures = capture_result.get("captures")
    capture_list = captures if isinstance(captures, list) else []
    capture_count = int(capture_result.get("capture_count", 0) or 0)
    categories = {str(x.get("category")) for x in capture_list if isinstance(x, dict)}
    pages = {int(x.get("page")) for x in capture_list if isinstance(x, dict) and isinstance(x.get("page"), int)}

    if bool(expect.get("require_non_empty")) and capture_count == 0:
        issues.append("capture_count is 0")

    if bool(expect.get("table_only")) and any(cat != "table" for cat in categories):
        issues.append(f"non-table categories found: {sorted(categories)}")

    pages_any = expect.get("pages_any")
    if isinstance(pages_any, list):
        expected = {int(p) for p in pages_any if isinstance(p, int)}
        if expected and pages.isdisjoint(expected):
            issues.append(f"expected pages_any {sorted(expected)} but got {sorted(pages)}")

    return len(issues) == 0, issues


def evaluate_risk(result: dict[str, Any], expect: dict[str, Any]) -> tuple[bool, list[str]]:
    issues: list[str] = []
    factors = result.get("risk_factors")

    if bool(expect.get("require_risk_factors")):
        if not isinstance(factors, list) or len(factors) == 0:
            issues.append("risk_factors is empty")

    if bool(expect.get("require_grounded")):
        if result.get("is_fact_checked") is not True:
            issues.append("is_fact_checked is not true")

    return len(issues) == 0, issues


def run_capture_case(file_path: Path, request: str, expect: dict[str, Any], api_key: str, case_dir: Path) -> list[dict[str, Any]]:
    payload, used_categories = parse_document_payload(
        file_path=file_path,
        upstage_api_key=api_key,
        base64_categories=DEFAULT_CAPTURE_CATEGORIES,
    )
    candidates = _extract_capture_candidates(payload, DEFAULT_CAPTURE_CATEGORIES)

    results: list[dict[str, Any]] = []

    # Baseline: rule-only keyword selector
    baseline_start = time.perf_counter()
    baseline_ids = _select_capture_block_ids_by_keywords(candidates, request)
    baseline_capture = extract_element_captures(
        payload=payload,
        source_file=file_path,
        output_dir=case_dir / "baseline",
        categories=DEFAULT_CAPTURE_CATEGORIES,
        text_pattern=None,
        used_categories=used_categories,
        selected_block_ids=set(baseline_ids),
        selection_metadata={
            "requested": request,
            "strategy": "keyword_only_baseline",
            "reason": "Keyword-only baseline",
            "candidate_count": len(candidates),
            "selected_block_ids": baseline_ids,
        },
    )
    baseline_elapsed = round(time.perf_counter() - baseline_start, 4)
    baseline_pass, baseline_issues = evaluate_capture(baseline_capture, expect)
    results.append(
        {
            "variant": "baseline",
            "status": "PASS" if baseline_pass else "FAIL",
            "elapsed_sec": baseline_elapsed,
            "issues": baseline_issues,
            "capture_count": baseline_capture.get("capture_count"),
            "selection_strategy": "keyword_only_baseline",
            "token_usage": None,
        }
    )

    # Skill: chat-first selector + guards
    skill_start = time.perf_counter()
    selection = select_capture_block_ids(
        payload=payload,
        categories=DEFAULT_CAPTURE_CATEGORIES,
        capture_request=request,
        upstage_api_key=api_key,
    )
    skill_capture = extract_element_captures(
        payload=payload,
        source_file=file_path,
        output_dir=case_dir / "skill",
        categories=DEFAULT_CAPTURE_CATEGORIES,
        text_pattern=None,
        used_categories=used_categories,
        selected_block_ids=set(selection.get("selected_block_ids", [])),
        selection_metadata=selection,
    )
    skill_elapsed = round(time.perf_counter() - skill_start, 4)
    skill_pass, skill_issues = evaluate_capture(skill_capture, expect)
    results.append(
        {
            "variant": "skill",
            "status": "PASS" if skill_pass else "FAIL",
            "elapsed_sec": skill_elapsed,
            "issues": skill_issues,
            "capture_count": skill_capture.get("capture_count"),
            "selection_strategy": selection.get("strategy", ""),
            "token_usage": None,
        }
    )

    return results


def run_risk_case(file_path: Path, expect: dict[str, Any], api_key: str) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []

    # Baseline: parse + risk extraction only (groundedness skipped)
    baseline_start = time.perf_counter()
    payload, _ = parse_document_payload(file_path=file_path, upstage_api_key=api_key, base64_categories=None)
    markdown_text = payload.get("text") if isinstance(payload.get("text"), str) else ""
    risk = extract_risk_factors(markdown_text, api_key)
    baseline_result = {
        "go_no_go_recommendation": risk.get("go_no_go_recommendation"),
        "risk_factors": risk.get("risk_factors"),
        "is_fact_checked": False,
    }
    baseline_elapsed = round(time.perf_counter() - baseline_start, 4)
    baseline_pass, baseline_issues = evaluate_risk(baseline_result, {**expect, "require_grounded": False})
    results.append(
        {
            "variant": "baseline",
            "status": "PASS" if baseline_pass else "FAIL",
            "elapsed_sec": baseline_elapsed,
            "issues": baseline_issues,
            "is_fact_checked": baseline_result["is_fact_checked"],
            "token_usage": None,
        }
    )

    # Skill: full pipeline
    skill_start = time.perf_counter()
    full = run_rfp_scanner(str(file_path))
    skill_elapsed = round(time.perf_counter() - skill_start, 4)
    skill_pass, skill_issues = evaluate_risk(full, expect)
    results.append(
        {
            "variant": "skill",
            "status": "PASS" if skill_pass else "FAIL",
            "elapsed_sec": skill_elapsed,
            "issues": skill_issues,
            "is_fact_checked": full.get("is_fact_checked"),
            "token_usage": None,
        }
    )

    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Run skill evaluation scenarios")
    parser.add_argument("--scenarios", default=str(DEFAULT_SCENARIOS), help="Scenario json path")
    parser.add_argument("--output-dir", default="", help="Output directory")
    args = parser.parse_args()

    api_key = os.getenv("UPSTAGE_API_KEY", "").strip()
    if not api_key:
        raise ValueError("UPSTAGE_API_KEY is required for run_skill_eval.py")

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = Path(args.output_dir).resolve() if args.output_dir else (DEFAULT_OUT_BASE / run_id).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    scenarios = load_scenarios(Path(args.scenarios).resolve())
    records: list[dict[str, Any]] = []

    for scenario in scenarios:
        scenario_id = str(scenario.get("id", ""))
        scenario_type = str(scenario.get("type", "")).strip().lower()
        rel_path = str(scenario.get("file_path", ""))
        file_path = _validate_file_path(str((ROOT / rel_path).resolve() if not Path(rel_path).is_absolute() else Path(rel_path)))
        expect = scenario.get("expect") if isinstance(scenario.get("expect"), dict) else {}

        if scenario_type == "capture":
            request = str(scenario.get("capture_request", "")).strip()
            case_dir = out_dir / "captures" / scenario_id
            case_dir.mkdir(parents=True, exist_ok=True)
            variants = run_capture_case(file_path, request, expect, api_key, case_dir)
        elif scenario_type == "risk":
            variants = run_risk_case(file_path, expect, api_key)
        else:
            raise ValueError(f"Unknown scenario type: {scenario_type}")

        for variant in variants:
            row = {
                "run_id": run_id,
                "timestamp_utc": utc_now_iso(),
                "scenario_id": scenario_id,
                "scenario_type": scenario_type,
                "file_path": str(file_path),
                **variant,
            }
            records.append(row)

    results_path = out_dir / "results.jsonl"
    results_path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n", encoding="utf-8")

    def stats(variant: str) -> dict[str, Any]:
        subset = [r for r in records if r["variant"] == variant]
        total = len(subset)
        passed = sum(1 for r in subset if r["status"] == "PASS")
        avg_elapsed = round(sum(float(r.get("elapsed_sec", 0.0) or 0.0) for r in subset) / total, 4) if total else 0.0
        return {"total": total, "passed": passed, "pass_rate": round((passed / total) * 100, 2) if total else 0.0, "avg_elapsed_sec": avg_elapsed}

    summary = {
        "run_id": run_id,
        "timestamp_utc": utc_now_iso(),
        "scenario_count": len(scenarios),
        "token_usage_available": False,
        "variants": {
            "baseline": stats("baseline"),
            "skill": stats("skill"),
        },
        "results_path": str(results_path),
    }

    summary_path = out_dir / "summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    report_md = out_dir / "report.md"
    lines = [
        "# Skill Eval Report",
        "",
        f"- Run ID: `{run_id}`",
        f"- Timestamp (UTC): `{summary['timestamp_utc']}`",
        f"- Scenario count: `{len(scenarios)}`",
        f"- Token usage available: `{summary['token_usage_available']}`",
        "",
        "## Variant Summary",
        "",
        f"- Baseline pass rate: `{summary['variants']['baseline']['pass_rate']}%`",
        f"- Skill pass rate: `{summary['variants']['skill']['pass_rate']}%`",
        f"- Baseline avg elapsed: `{summary['variants']['baseline']['avg_elapsed_sec']}s`",
        f"- Skill avg elapsed: `{summary['variants']['skill']['avg_elapsed_sec']}s`",
        "",
        "## Artifacts",
        "",
        f"- Results JSONL: `{results_path}`",
        f"- Summary JSON: `{summary_path}`",
    ]
    report_md.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Report written: {report_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
