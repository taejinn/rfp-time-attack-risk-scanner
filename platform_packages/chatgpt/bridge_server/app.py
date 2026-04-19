"""FastAPI bridge server for ChatGPT Actions integration."""

from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Tuple

from fastapi import FastAPI, Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field


ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rfp_scanner import run_rfp_scanner  # noqa: E402


SUPPORTED_EXTENSIONS = {".hwp", ".hwpx", ".pdf"}
BRIDGE_ALLOWED_ROOTS_ENV = "BRIDGE_ALLOWED_ROOTS"
BRIDGE_OUTPUT_ROOT_ENV = "BRIDGE_OUTPUT_ROOT"

app = FastAPI(
    title="RFP Time-Attack & Risk Scanner API",
    version="1.3.0",
    description="ChatGPT Actions bridge for Upstage-based RFP scanner.",
)


class ScanRequest(BaseModel):
    file_path: str = Field(..., description="Absolute path to .hwp/.hwpx/.pdf file")
    capture_output_dir: Optional[str] = Field(default=None)
    capture_request: Optional[str] = Field(default=None)


class SelectiveCaptureRequest(BaseModel):
    file_path: str = Field(..., description="Absolute path to .hwp/.hwpx/.pdf file")
    capture_output_dir: Optional[str] = Field(default=None)
    capture_request: str = Field(...)


def _error_response(message: str, error_type: str, status_code: int) -> JSONResponse:
    payload = {
        "status": "error",
        "error_type": error_type,
        "message": message,
    }
    return JSONResponse(payload, status_code=status_code)


def _require_auth(authorization: Optional[str]) -> Tuple[bool, Optional[JSONResponse]]:
    expected = os.getenv("BRIDGE_API_TOKEN", "").strip()
    if not expected:
        return (
            False,
            _error_response(
                "Server is missing BRIDGE_API_TOKEN configuration.",
                "RuntimeError",
                500,
            ),
        )

    if not authorization:
        return (
            False,
            _error_response("Missing Authorization header.", "PermissionError", 401),
        )

    token = authorization.removeprefix("Bearer ").strip()
    if not token or token != expected:
        return (
            False,
            _error_response("Invalid bearer token.", "PermissionError", 401),
        )

    return True, None


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _load_allowed_roots() -> list[Path]:
    raw = os.getenv(BRIDGE_ALLOWED_ROOTS_ENV, "").strip()
    if not raw:
        raise RuntimeError(f"Server is missing {BRIDGE_ALLOWED_ROOTS_ENV} configuration.")

    roots: list[Path] = []
    for item in [token.strip() for token in raw.split(",") if token.strip()]:
        candidate = Path(item).expanduser()
        if not candidate.is_absolute():
            raise RuntimeError(f"{BRIDGE_ALLOWED_ROOTS_ENV} must contain absolute paths only.")
        try:
            resolved = candidate.resolve(strict=True)
        except FileNotFoundError as exc:
            raise RuntimeError(
                f"{BRIDGE_ALLOWED_ROOTS_ENV} contains a missing path: {candidate}"
            ) from exc
        if not resolved.is_dir():
            raise RuntimeError(
                f"{BRIDGE_ALLOWED_ROOTS_ENV} contains a non-directory path: {candidate}"
            )
        roots.append(resolved)

    if not roots:
        raise RuntimeError(f"{BRIDGE_ALLOWED_ROOTS_ENV} is empty after parsing.")
    return roots


def _load_output_root() -> Path:
    raw = os.getenv(BRIDGE_OUTPUT_ROOT_ENV, "").strip()
    if not raw:
        raise RuntimeError(f"Server is missing {BRIDGE_OUTPUT_ROOT_ENV} configuration.")

    output_root = Path(raw).expanduser()
    if not output_root.is_absolute():
        raise RuntimeError(f"{BRIDGE_OUTPUT_ROOT_ENV} must be an absolute path.")

    resolved = output_root.resolve()
    resolved.mkdir(parents=True, exist_ok=True)
    if not resolved.is_dir():
        raise RuntimeError(f"{BRIDGE_OUTPUT_ROOT_ENV} must point to a directory.")
    return resolved


def _validate_input_path(file_path: str) -> Path:
    path = Path(file_path).expanduser()
    if not path.is_absolute():
        raise ValueError("Invalid file_path.")

    allowed_roots = _load_allowed_roots()

    try:
        resolved = path.resolve(strict=True)
    except FileNotFoundError as exc:
        raise ValueError("Input file is not accessible.") from exc

    if not resolved.is_file():
        raise ValueError("Input file is not accessible.")
    if resolved.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("Unsupported file extension. Allowed: .hwp, .hwpx, .pdf")

    if not any(_is_within(resolved, root) for root in allowed_roots):
        raise ValueError("Input file is outside configured allowlist.")

    return resolved


def _resolve_capture_output_dir(capture_output_dir: Optional[str], output_root: Optional[Path] = None) -> Path:
    root = output_root or _load_output_root()
    if capture_output_dir:
        requested = Path(capture_output_dir).expanduser()
        if not requested.is_absolute():
            raise ValueError("capture_output_dir must be absolute when provided.")
        resolved = requested.resolve()
        if not _is_within(resolved, root):
            raise ValueError("capture_output_dir is outside configured output root.")
        resolved.mkdir(parents=True, exist_ok=True)
        return resolved

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    auto_dir = (root / "captures" / run_id).resolve()
    auto_dir.mkdir(parents=True, exist_ok=True)
    return auto_dir


def _empty_capture_result(file_path: Path, capture_output_dir: Optional[str]) -> dict[str, Any]:
    captures_json = ""
    captures_markdown = ""
    if capture_output_dir:
        base = Path(capture_output_dir).expanduser().resolve() / file_path.stem
        captures_json = str(base / "captures.json")
        captures_markdown = str(base / "captures.md")
    return {
        "capture_count": 0,
        "used_base64_categories": [],
        "captures_json": captures_json,
        "captures_markdown": captures_markdown,
        "captures": [],
        "table_export_count": 0,
        "table_exports": [],
    }


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "service": "rfp-chatgpt-bridge"}


@app.post("/scan")
def scan_endpoint(request: ScanRequest, authorization: Optional[str] = Header(default=None)) -> Any:
    allowed, auth_error = _require_auth(authorization)
    if not allowed:
        return auth_error

    try:
        path = _validate_input_path(request.file_path)
        output_root = _load_output_root()
        capture_output_dir = None
        if request.capture_output_dir is not None or request.capture_request:
            capture_output_dir = str(_resolve_capture_output_dir(request.capture_output_dir, output_root))
        result = run_rfp_scanner(
            file_path=str(path),
            capture_output_dir=capture_output_dir,
            capture_request=request.capture_request,
        )
        return JSONResponse(result, status_code=200)
    except ValueError as exc:
        return _error_response(str(exc), type(exc).__name__, 400)
    except Exception as exc:  # noqa: BLE001
        return _error_response(str(exc), type(exc).__name__, 500)


@app.post("/capture/selective")
def selective_capture_endpoint(
    request: SelectiveCaptureRequest,
    authorization: Optional[str] = Header(default=None),
) -> Any:
    allowed, auth_error = _require_auth(authorization)
    if not allowed:
        return auth_error

    try:
        path = _validate_input_path(request.file_path)
        output_root = _load_output_root()
        capture_output_dir = str(_resolve_capture_output_dir(request.capture_output_dir, output_root))
        result = run_rfp_scanner(
            file_path=str(path),
            capture_output_dir=capture_output_dir,
            capture_request=request.capture_request,
        )
        captures = result.get("captures") if isinstance(result, dict) else None
        if not isinstance(captures, dict):
            captures = _empty_capture_result(path, capture_output_dir)
        payload = {
            "file_path": str(path),
            "captures": captures,
        }
        return JSONResponse(payload, status_code=200)
    except ValueError as exc:
        return _error_response(str(exc), type(exc).__name__, 400)
    except Exception as exc:  # noqa: BLE001
        return _error_response(str(exc), type(exc).__name__, 500)
