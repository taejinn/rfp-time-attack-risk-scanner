#!/usr/bin/env python3
"""Validate ChatGPT OpenAPI contract, sample payloads, and live bridge behavior."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

import requests
import yaml


ROOT = Path(__file__).resolve().parents[1]
OPENAPI_PATH = ROOT / "platform_packages" / "chatgpt" / "openapi.yaml"
BRIDGE_APP_DIR = ROOT / "platform_packages" / "chatgpt" / "bridge_server"
SAMPLE_SCAN_RESPONSE = ROOT / "platform_packages" / "chatgpt" / "examples" / "scan_response.sample.json"
SAMPLE_SELECTIVE_RESPONSE = (
    ROOT / "platform_packages" / "chatgpt" / "examples" / "selective_capture_response.sample.json"
)
SAMPLE_PUBLIC_FILE = ROOT / "samples" / "public" / "demo_rfp.pdf"


class ValidationError(Exception):
    pass


def load_openapi() -> dict[str, Any]:
    return yaml.safe_load(OPENAPI_PATH.read_text(encoding="utf-8"))


def resolve_ref(doc: dict[str, Any], ref: str) -> dict[str, Any]:
    if not ref.startswith("#/components/schemas/"):
        raise ValidationError(f"Unsupported $ref: {ref}")
    name = ref.split("/")[-1]
    schemas = doc.get("components", {}).get("schemas", {})
    if name not in schemas:
        raise ValidationError(f"Schema not found for ref: {ref}")
    return schemas[name]


def validate_type(expected: Any, value: Any) -> bool:
    mapping = {
        "object": dict,
        "array": list,
        "string": str,
        "integer": int,
        "boolean": bool,
        "null": type(None),
    }

    if isinstance(expected, list):
        return any(validate_type(item, value) for item in expected)

    py_type = mapping.get(expected)
    if py_type is None:
        return True
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    return isinstance(value, py_type)


def validate_schema(doc: dict[str, Any], schema: dict[str, Any], value: Any, path: str) -> None:
    if "$ref" in schema:
        validate_schema(doc, resolve_ref(doc, schema["$ref"]), value, path)
        return

    if "type" in schema and not validate_type(schema["type"], value):
        raise ValidationError(f"{path}: expected type {schema['type']}, got {type(value).__name__}")

    if "enum" in schema and value not in schema["enum"]:
        raise ValidationError(f"{path}: value `{value}` not in enum {schema['enum']}")

    if isinstance(value, int) and "minimum" in schema and value < schema["minimum"]:
        raise ValidationError(f"{path}: value {value} below minimum {schema['minimum']}")

    if isinstance(value, dict):
        required = schema.get("required", [])
        for key in required:
            if key not in value:
                raise ValidationError(f"{path}: missing required key `{key}`")

        properties = schema.get("properties", {})
        for key, child in properties.items():
            if key in value:
                validate_schema(doc, child, value[key], f"{path}.{key}")

        if schema.get("additionalProperties") is False:
            unknown = sorted(set(value.keys()) - set(properties.keys()))
            if unknown:
                raise ValidationError(f"{path}: unknown keys {unknown}")

    if isinstance(value, list):
        item_schema = schema.get("items")
        if item_schema:
            for idx, item in enumerate(value):
                validate_schema(doc, item_schema, item, f"{path}[{idx}]")


def validate_samples(doc: dict[str, Any]) -> None:
    scan_schema = resolve_ref(doc, "#/components/schemas/ScanResponse")
    selective_schema = resolve_ref(doc, "#/components/schemas/SelectiveCaptureResponse")

    scan_value = json.loads(SAMPLE_SCAN_RESPONSE.read_text(encoding="utf-8"))
    selective_value = json.loads(SAMPLE_SELECTIVE_RESPONSE.read_text(encoding="utf-8"))

    validate_schema(doc, scan_schema, scan_value, "ScanResponse")
    validate_schema(doc, selective_schema, selective_value, "SelectiveCaptureResponse")


def validate_dummy_runtime(doc: dict[str, Any]) -> None:
    cmd = [
        "python3",
        str(ROOT / "skills" / "rfp-time-attack-risk-scanner" / "scripts" / "run_scan.py"),
        str(SAMPLE_PUBLIC_FILE),
        "--dummy",
    ]
    completed = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        raise ValidationError(f"Dummy runtime failed: {completed.stderr.strip()}")

    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise ValidationError(f"Dummy runtime did not return JSON: {exc}") from exc

    scan_schema = resolve_ref(doc, "#/components/schemas/ScanResponse")
    validate_schema(doc, scan_schema, payload, "DummyScanResponse")


def _pick_free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])
    finally:
        sock.close()


def _wait_until_ready(base_url: str, process: subprocess.Popen[str], timeout_sec: float = 20.0) -> None:
    start = time.time()
    while time.time() - start < timeout_sec:
        if process.poll() is not None:
            raise ValidationError("Bridge server exited before becoming ready.")
        try:
            resp = requests.get(f"{base_url}/health", timeout=1.5)
            if resp.status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(0.25)
    raise ValidationError("Bridge server readiness timeout.")


def validate_bridge_runtime(doc: dict[str, Any]) -> None:
    if not (BRIDGE_APP_DIR / "app.py").exists():
        raise ValidationError(f"Bridge app missing: {BRIDGE_APP_DIR / 'app.py'}")

    probe = subprocess.run(
        ["python3", "-c", "import fastapi, uvicorn"],
        capture_output=True,
        text=True,
        check=False,
    )
    if probe.returncode != 0:
        raise ValidationError(
            "Bridge validation requires fastapi and uvicorn. "
            "Install with: python3 -m pip install -r platform_packages/chatgpt/bridge_server/requirements.txt"
        )

    port = _pick_free_port()
    base_url = f"http://127.0.0.1:{port}"
    env = os.environ.copy()
    env["BRIDGE_API_TOKEN"] = "bridge-test-token"
    env["BRIDGE_ALLOWED_ROOTS"] = str((ROOT / "samples" / "public").resolve())
    env["BRIDGE_OUTPUT_ROOT"] = str((ROOT / ".artifacts" / "bridge_output").resolve())
    env["RFP_SCANNER_DUMMY"] = "1"

    cmd = [
        "python3",
        "-m",
        "uvicorn",
        "app:app",
        "--app-dir",
        str(BRIDGE_APP_DIR),
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--log-level",
        "warning",
    ]

    process = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    disallowed_file = None

    try:
        _wait_until_ready(base_url, process)

        err_schema = resolve_ref(doc, "#/components/schemas/ErrorResponse")
        scan_schema = resolve_ref(doc, "#/components/schemas/ScanResponse")
        selective_schema = resolve_ref(doc, "#/components/schemas/SelectiveCaptureResponse")

        # 1) Unauthorized should return ErrorResponse.
        unauthorized = requests.post(
            f"{base_url}/scan",
            json={"file_path": str(SAMPLE_PUBLIC_FILE.resolve())},
            timeout=10,
        )
        if unauthorized.status_code != 401:
            raise ValidationError(f"Unauthorized status mismatch: {unauthorized.status_code}")
        validate_schema(doc, err_schema, unauthorized.json(), "BridgeUnauthorized")

        headers = {"Authorization": "Bearer bridge-test-token"}

        # 2) Invalid path must return 400 ErrorResponse.
        bad_path = requests.post(
            f"{base_url}/scan",
            headers=headers,
            json={"file_path": "relative/path.pdf"},
            timeout=10,
        )
        if bad_path.status_code != 400:
            raise ValidationError(f"Bad path status mismatch: {bad_path.status_code}")
        validate_schema(doc, err_schema, bad_path.json(), "BridgeBadPath")

        # 3) Disallowed root must return 400 ErrorResponse.
        with tempfile.NamedTemporaryFile(prefix="bridge_disallowed_", suffix=".pdf", delete=False) as fp:
            fp.write(b"%PDF-1.4\n% bridge_disallowed_root_test\n")
            disallowed_file = Path(fp.name).resolve()

        disallowed_root = requests.post(
            f"{base_url}/scan",
            headers=headers,
            json={"file_path": str(disallowed_file)},
            timeout=10,
        )
        if disallowed_root.status_code != 400:
            raise ValidationError(f"Disallowed root status mismatch: {disallowed_root.status_code}")
        validate_schema(doc, err_schema, disallowed_root.json(), "BridgeDisallowedRoot")

        # 4) Invalid extension must return 400 ErrorResponse.
        bad_ext = requests.post(
            f"{base_url}/scan",
            headers=headers,
            json={"file_path": str((ROOT / "requirements.txt").resolve())},
            timeout=10,
        )
        if bad_ext.status_code != 400:
            raise ValidationError(f"Bad extension status mismatch: {bad_ext.status_code}")
        validate_schema(doc, err_schema, bad_ext.json(), "BridgeBadExt")

        sample_file = str(SAMPLE_PUBLIC_FILE.resolve())

        # 5) /scan success schema.
        scan_ok = requests.post(
            f"{base_url}/scan",
            headers=headers,
            json={
                "file_path": sample_file,
                "capture_request": "4페이지 표만 캡처",
            },
            timeout=20,
        )
        if scan_ok.status_code != 200:
            raise ValidationError(f"Scan success status mismatch: {scan_ok.status_code} {scan_ok.text[:200]}")
        validate_schema(doc, scan_schema, scan_ok.json(), "BridgeScanResponse")

        # 6) Disallowed output path should return 400 ErrorResponse.
        disallowed_output = requests.post(
            f"{base_url}/capture/selective",
            headers=headers,
            json={
                "file_path": sample_file,
                "capture_output_dir": str((Path("/tmp") / "bridge_contract_tmp").resolve()),
                "capture_request": "4페이지 표만 캡처",
            },
            timeout=20,
        )
        if disallowed_output.status_code != 400:
            raise ValidationError(
                f"Disallowed output status mismatch: {disallowed_output.status_code} {disallowed_output.text[:200]}"
            )
        validate_schema(doc, err_schema, disallowed_output.json(), "BridgeDisallowedOutput")

        # 7) /capture/selective success schema.
        selective_ok = requests.post(
            f"{base_url}/capture/selective",
            headers=headers,
            json={
                "file_path": sample_file,
                "capture_request": "4페이지 표만 캡처",
            },
            timeout=20,
        )
        if selective_ok.status_code != 200:
            raise ValidationError(
                f"Selective capture status mismatch: {selective_ok.status_code} {selective_ok.text[:200]}"
            )
        validate_schema(doc, selective_schema, selective_ok.json(), "BridgeSelectiveResponse")

    except requests.RequestException as exc:
        raise ValidationError(f"Bridge request failed: {exc}") from exc
    finally:
        if disallowed_file is not None:
            try:
                disallowed_file.unlink(missing_ok=True)
            except OSError:
                pass
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()


def main() -> int:
    if not OPENAPI_PATH.exists():
        print(f"Missing OpenAPI file: {OPENAPI_PATH}")
        return 1

    doc = load_openapi()

    try:
        validate_samples(doc)
        validate_dummy_runtime(doc)
        validate_bridge_runtime(doc)
    except ValidationError as exc:
        print(f"ChatGPT contract validation failed: {exc}")
        return 1

    print("ChatGPT contract validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
