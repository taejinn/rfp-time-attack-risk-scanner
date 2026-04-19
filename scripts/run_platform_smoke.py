#!/usr/bin/env python3
"""Local smoke checks for multi-platform registration readiness."""

from __future__ import annotations

import argparse
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
OUT_BASE = ROOT / ".artifacts" / "platform_smoke_runs"
PUBLIC_SAMPLE = ROOT / "samples" / "public" / "demo_rfp.pdf"

BUNDLE_REL_FILES = [
    "SKILL.md",
    "scripts/run_scan.py",
    "references/upstage-for-agents.md",
    "examples/example-prompts.md",
    "runtime/rfp_scanner.py",
]

BUNDLES = {
    "codex": ROOT / "platform_packages" / "codex" / "skill" / "rfp-time-attack-risk-scanner",
    "claude": ROOT / "platform_packages" / "claude" / "skills" / "rfp-time-attack-risk-scanner",
    "claude_cowork": ROOT / "platform_packages" / "claude-cowork" / "skills" / "rfp-time-attack-risk-scanner",
}


def run_cmd(cmd: list[str]) -> tuple[int, str, str]:
    completed = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return completed.returncode, completed.stdout, completed.stderr


def check_file(path: Path) -> dict[str, Any]:
    return {"path": str(path), "exists": path.exists()}


def bundle_file_checks() -> dict[str, dict[str, Any]]:
    checks: dict[str, dict[str, Any]] = {}
    for name, bundle_dir in BUNDLES.items():
        for rel in BUNDLE_REL_FILES:
            key = f"{name}:{rel}"
            checks[key] = check_file(bundle_dir / rel)
    checks["chatgpt_openapi"] = check_file(ROOT / "platform_packages" / "chatgpt" / "openapi.yaml")
    checks["chatgpt_bridge_app"] = check_file(
        ROOT / "platform_packages" / "chatgpt" / "bridge_server" / "app.py"
    )
    return checks


def run_bundle_dummy(bundle_dir: Path) -> tuple[int, str, str]:
    return run_cmd(
        [
            "python3",
            str(bundle_dir / "scripts" / "run_scan.py"),
            str(PUBLIC_SAMPLE),
            "--dummy",
        ]
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Run local platform readiness smoke checks")
    parser.add_argument("--output-dir", default="", help="Optional output directory")
    args = parser.parse_args()

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = Path(args.output_dir).resolve() if args.output_dir else (OUT_BASE / run_id).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    file_checks = bundle_file_checks()

    sync_code, sync_out, sync_err = run_cmd(["python3", str(ROOT / "scripts" / "sync_platform_skills.py"), "--check"])
    lint_code, lint_out, lint_err = run_cmd(["python3", str(ROOT / "scripts" / "skill_spec_lint.py")])
    groundedness_code, groundedness_out, groundedness_err = run_cmd(
        ["python3", str(ROOT / "scripts" / "validate_groundedness_policy.py")]
    )
    file_policy_code, file_policy_out, file_policy_err = run_cmd(
        ["python3", str(ROOT / "scripts" / "validate_file_validation_policy.py")]
    )
    keyscan_code, keyscan_out, keyscan_err = run_cmd(["python3", str(ROOT / "scripts" / "scan_hardcoded_keys.py")])
    abs_path_code, abs_path_out, abs_path_err = run_cmd(
        ["python3", str(ROOT / "scripts" / "scan_absolute_paths.py")]
    )
    large_file_code, large_file_out, large_file_err = run_cmd(
        ["python3", str(ROOT / "scripts" / "check_large_files.py")]
    )
    chatgpt_code, chatgpt_out, chatgpt_err = run_cmd(["python3", str(ROOT / "scripts" / "validate_chatgpt_contract.py")])

    canonical_code, canonical_out, canonical_err = run_cmd(
        [
            "python3",
            str(ROOT / "skills" / "rfp-time-attack-risk-scanner" / "scripts" / "run_scan.py"),
            str(PUBLIC_SAMPLE),
            "--dummy",
        ]
    )

    bundle_runs: dict[str, dict[str, Any]] = {}
    for name, bundle_dir in BUNDLES.items():
        code, out, err = run_bundle_dummy(bundle_dir)
        bundle_runs[name] = {"code": code, "stdout": out.strip(), "stderr": err.strip()}

    result = {
        "run_id": run_id,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "checks": {
            "files": file_checks,
            "sync_check": {"code": sync_code, "stdout": sync_out.strip(), "stderr": sync_err.strip()},
            "skill_lint": {"code": lint_code, "stdout": lint_out.strip(), "stderr": lint_err.strip()},
            "groundedness_policy": {
                "code": groundedness_code,
                "stdout": groundedness_out.strip(),
                "stderr": groundedness_err.strip(),
            },
            "file_validation_policy": {
                "code": file_policy_code,
                "stdout": file_policy_out.strip(),
                "stderr": file_policy_err.strip(),
            },
            "hardcoded_key_scan": {
                "code": keyscan_code,
                "stdout": keyscan_out.strip(),
                "stderr": keyscan_err.strip(),
            },
            "absolute_path_scan": {
                "code": abs_path_code,
                "stdout": abs_path_out.strip(),
                "stderr": abs_path_err.strip(),
            },
            "large_file_gate": {
                "code": large_file_code,
                "stdout": large_file_out.strip(),
                "stderr": large_file_err.strip(),
            },
            "chatgpt_contract": {"code": chatgpt_code, "stdout": chatgpt_out.strip(), "stderr": chatgpt_err.strip()},
            "canonical_dummy": {"code": canonical_code, "stdout": canonical_out.strip(), "stderr": canonical_err.strip()},
            "bundle_dummy": bundle_runs,
        },
    }

    all_bundle_ok = all(item["code"] == 0 for item in bundle_runs.values())
    all_ok = (
        all(item["exists"] for item in file_checks.values())
        and sync_code == 0
        and lint_code == 0
        and groundedness_code == 0
        and file_policy_code == 0
        and keyscan_code == 0
        and abs_path_code == 0
        and large_file_code == 0
        and chatgpt_code == 0
        and canonical_code == 0
        and all_bundle_ok
    )
    result["status"] = "PASS" if all_ok else "FAIL"

    json_path = out_dir / "smoke.json"
    json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    md_path = out_dir / "smoke.md"
    lines = [
        "# Platform Smoke Report",
        "",
        f"- Run ID: `{run_id}`",
        f"- Status: `{result['status']}`",
        "",
        "## Command Checks",
        "",
        f"- sync --check: `{sync_code}`",
        f"- skill lint: `{lint_code}`",
        f"- groundedness policy: `{groundedness_code}`",
        f"- file validation policy: `{file_policy_code}`",
        f"- hardcoded key scan: `{keyscan_code}`",
        f"- absolute path scan: `{abs_path_code}`",
        f"- large file gate: `{large_file_code}`",
        f"- chatgpt contract (+bridge): `{chatgpt_code}`",
        f"- canonical dummy runtime: `{canonical_code}`",
    ]
    for name, run in bundle_runs.items():
        lines.append(f"- bundle `{name}` dummy runtime: `{run['code']}`")
    lines += [
        "",
        "## Artifact",
        "",
        f"- JSON: `{json_path}`",
    ]
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(json.dumps({"status": result["status"], "json": str(json_path), "md": str(md_path)}, ensure_ascii=False))
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
