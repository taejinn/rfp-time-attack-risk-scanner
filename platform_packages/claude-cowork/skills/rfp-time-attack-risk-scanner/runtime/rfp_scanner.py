"""RFP Time-Attack & Risk Scanner pipeline (Upstage-only)."""

from __future__ import annotations

import base64
import csv
import json
import logging
import mimetypes
import os
import re
from html import unescape
from pathlib import Path
from typing import Any

import requests

# Supported document formats.
SUPPORTED_EXTENSIONS = {".hwp", ".hwpx", ".pdf"}
PREFERRED_MIME_TYPES = {
    ".hwp": "application/x-hwp",
    ".hwpx": "application/octet-stream",
    ".pdf": "application/pdf",
}
DEFAULT_MAX_FILE_SIZE_MB = 50
MAX_FILE_SIZE_ENV = "RFP_MAX_FILE_SIZE_MB"

# Upstage endpoints.
DOCUMENT_PARSE_URL = "https://api.upstage.ai/v1/document-ai/document-parse"
DOCUMENT_PARSE_FALLBACK_URL = "https://api.upstage.ai/v1/document-digitization"
SOLAR_CHAT_URL = "https://api.upstage.ai/v1/chat/completions"
GROUNDEDNESS_CHECK_URL = "https://api.upstage.ai/v1/solar/groundedness-check"

LOGGER = logging.getLogger(__name__)
DEFAULT_CAPTURE_CATEGORIES = ["table", "paragraph", "heading1", "list"]
DEFAULT_CAPTURE_TEXT_PATTERN = (
    r"(?i)(^\s*문제\s*\d+|^\s*\d+[\.\)]\s+|^\s*q\s*\d+|배점|정답|선택지)"
)
DEFAULT_CAPTURE_SELECTOR_MAX_CANDIDATES = 120
DEFAULT_CAPTURE_SELECTOR_MAX_OUTPUT = 20

GROUNDEDNESS_CHAT_FALLBACK_ENV = "GROUNDEDNESS_CHAT_FALLBACK"


def _get_required_env(var_name: str) -> str:
    """Return an environment variable value or raise ValueError if missing."""
    value = os.getenv(var_name, "").strip()
    if not value:
        raise ValueError(f"Missing required environment variable: {var_name}")
    return value


def _is_truthy_env(var_name: str) -> bool:
    """Interpret a common boolean environment variable format."""
    value = os.getenv(var_name, "").strip().lower()
    return value in {"1", "true", "yes", "on"}


def _get_max_file_size_mb() -> int:
    """Return configured max input file size in MB."""
    raw = os.getenv(MAX_FILE_SIZE_ENV, str(DEFAULT_MAX_FILE_SIZE_MB)).strip()
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(
            f"Invalid {MAX_FILE_SIZE_ENV} value `{raw}`. Use a positive integer."
        ) from exc
    if value <= 0:
        raise ValueError(f"{MAX_FILE_SIZE_ENV} must be greater than 0.")
    return value


def _validate_file_path(file_path: str) -> Path:
    """Validate file existence and extension before calling external APIs."""
    candidate = Path(file_path)
    if not candidate.exists() or not candidate.is_file():
        raise ValueError(f"Input file does not exist or is not a file: {file_path}")

    if candidate.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file format: {candidate.suffix}. "
            f"Supported formats are: {sorted(SUPPORTED_EXTENSIONS)}"
        )

    max_size_mb = _get_max_file_size_mb()
    size_bytes = candidate.stat().st_size
    size_mb = size_bytes / (1024 * 1024)
    if size_mb > max_size_mb:
        raise ValueError(
            "Input file is too large for this scanner. "
            f"Current size: {size_mb:.2f}MB, limit: {max_size_mb}MB. "
            "Please reduce file size or split the document before retrying."
        )

    return candidate


def _detect_upload_mime_type(file_path: Path) -> str:
    """Return stable MIME type for upload payloads."""
    suffix = file_path.suffix.lower()
    if suffix in PREFERRED_MIME_TYPES:
        return PREFERRED_MIME_TYPES[suffix]
    return mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"


def _parse_response_json(response: requests.Response, api_name: str) -> dict[str, Any]:
    """Return JSON body for HTTP 200 responses, otherwise raise clear errors."""
    if response.status_code != 200:
        preview = response.text[:500].strip()
        LOGGER.error("%s failed (HTTP %s): %s", api_name, response.status_code, preview)
        raise RuntimeError(
            f"{api_name} failed with HTTP {response.status_code}. "
            f"Response: {preview}"
        )

    try:
        payload = response.json()
    except json.JSONDecodeError as exc:
        LOGGER.exception("%s returned non-JSON response", api_name)
        raise RuntimeError(f"{api_name} returned invalid JSON response: {exc}") from exc

    if not isinstance(payload, dict):
        raise RuntimeError(f"{api_name} returned unexpected JSON type: {type(payload).__name__}")

    return payload


def _html_to_text(html: str) -> str:
    """Convert simple HTML content into plain text."""
    if not html:
        return ""
    # Preserve line breaks for common block/line-break tags.
    text = re.sub(r"(?i)<br\\s*/?>", "\n", html)
    text = re.sub(r"(?i)</p\\s*>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = unescape(text)
    # Normalize repeated blank lines.
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _extract_element_text(content: Any) -> str:
    """Extract a readable text snippet from element content object/string."""
    if isinstance(content, str):
        return content.strip()
    if not isinstance(content, dict):
        return ""

    for key in ("markdown", "text"):
        value = content.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    html = content.get("html")
    if isinstance(html, str) and html.strip():
        return _html_to_text(html)
    return ""


def _normalize_b64(value: str) -> str:
    """Accept both raw base64 and data URL-style base64 fields."""
    text = value.strip()
    if text.startswith("data:"):
        parts = text.split(",", 1)
        if len(parts) == 2:
            return parts[1]
    return text


def _detect_image_ext(data: bytes) -> str:
    """Infer image extension from binary signature."""
    if data.startswith(b"\x89PNG"):
        return "png"
    if data.startswith(b"\xFF\xD8\xFF"):
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return "bin"


def _safe_fragment(raw: str) -> str:
    """Normalize a value to filesystem-safe token."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", raw).strip("_")
    return cleaned or "block"


def _shorten_text(text: str, max_len: int = 220) -> str:
    """Single-line preview with bounded length."""
    compact = re.sub(r"\s+", " ", text).strip()
    if len(compact) <= max_len:
        return compact
    return compact[: max_len - 3] + "..."


def _split_markdown_table_row(line: str) -> list[str]:
    """Split a markdown table row into normalized cells."""
    raw_cells = [cell.strip() for cell in line.strip().split("|")]
    if raw_cells and raw_cells[0] == "":
        raw_cells = raw_cells[1:]
    if raw_cells and raw_cells[-1] == "":
        raw_cells = raw_cells[:-1]
    return raw_cells


def _is_markdown_table_separator_row(cells: list[str]) -> bool:
    """Return True for markdown separator rows like | --- | :---: |."""
    if not cells:
        return False
    for cell in cells:
        token = cell.replace(" ", "")
        if not re.fullmatch(r":?-{3,}:?", token):
            return False
    return True


def _parse_markdown_table(text: str) -> tuple[list[str], list[list[str]]] | None:
    """Parse markdown-like table text into header and row matrix."""
    rows: list[list[str]] = []
    for line in text.splitlines():
        if line.count("|") < 2:
            continue
        cells = _split_markdown_table_row(line)
        if cells:
            rows.append(cells)

    if len(rows) < 2:
        return None

    header: list[str] | None = None
    body: list[list[str]] = []
    for row in rows:
        if _is_markdown_table_separator_row(row):
            continue
        if header is None:
            header = row
        else:
            body.append(row)

    if header is None:
        return None

    width = max(len(header), *(len(row) for row in body), 1)
    normalized_header = (header + [""] * width)[:width]
    normalized_body = [(row + [""] * width)[:width] for row in body]
    return normalized_header, normalized_body


def _normalize_table_headers(headers: list[str]) -> list[str]:
    """Build unique JSON-safe header names while preserving readability."""
    seen: dict[str, int] = {}
    normalized: list[str] = []
    for index, header in enumerate(headers, start=1):
        base = re.sub(r"\s+", " ", header).strip() or f"column_{index}"
        count = seen.get(base, 0) + 1
        seen[base] = count
        normalized.append(base if count == 1 else f"{base}_{count}")
    return normalized


def _export_table_capture_files(
    *,
    text: str,
    page: int,
    block_id: str,
    tables_dir: Path,
) -> dict[str, Any] | None:
    """Export parsed table text into CSV/JSON files."""
    parsed = _parse_markdown_table(text)
    if not parsed:
        return None

    headers, rows = parsed
    safe_block_id = _safe_fragment(block_id)
    stem = f"p{page:03d}_table_{safe_block_id}"
    csv_path = tables_dir / f"{stem}.csv"
    json_path = tables_dir / f"{stem}.json"

    with csv_path.open("w", encoding="utf-8", newline="") as fp:
        writer = csv.writer(fp)
        writer.writerow(headers)
        for row in rows:
            writer.writerow(row)

    normalized_headers = _normalize_table_headers(headers)
    json_rows = [
        {normalized_headers[index]: row[index] for index in range(len(normalized_headers))}
        for row in rows
    ]
    json_payload = {
        "block_id": block_id,
        "page": page,
        "columns": normalized_headers,
        "rows": json_rows,
    }
    json_path.write_text(
        json.dumps(json_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return {
        "block_id": block_id,
        "page": page,
        "csv_path": str(csv_path),
        "json_path": str(json_path),
        "column_count": len(normalized_headers),
        "row_count": len(rows),
    }


def _extract_capture_candidates(
    payload: dict[str, Any],
    categories: list[str],
) -> list[dict[str, Any]]:
    """Build candidate element list that can be captured as images."""
    selected_set = set(categories)
    elements = payload.get("elements")
    if not isinstance(elements, list):
        return []

    candidates: list[dict[str, Any]] = []
    for element_index, element in enumerate(elements):
        if not isinstance(element, dict):
            continue
        category = str(element.get("category", "unknown"))
        if category not in selected_set:
            continue
        base64_value = element.get("base64_encoding")
        if not isinstance(base64_value, str) or not base64_value.strip():
            continue
        block_id = str(element.get("id", f"idx_{element_index}"))
        page = int(element.get("page", 0) or 0)
        text_preview = _shorten_text(_extract_element_text(element.get("content")))
        candidates.append(
            {
                "block_id": block_id,
                "page": page,
                "category": category,
                "text_preview": text_preview,
            }
        )
    return candidates


def _tokenize_capture_request(capture_request: str) -> list[str]:
    """Tokenize Korean/English request text for lexical fallback."""
    lowered = capture_request.lower()
    tokens = re.findall(r"[0-9a-z가-힣]{2,}", lowered)
    stopwords = {
        "캡처",
        "저장",
        "이미지",
        "영역",
        "요소",
        "부분",
        "해줘",
        "해주세요",
        "capture",
        "save",
        "image",
        "only",
        "just",
        "that",
        "this",
    }
    return [token for token in tokens if token not in stopwords]


def _extract_requested_pages(capture_request: str) -> set[int]:
    """Extract page constraints like '3페이지' from request."""
    pages = {int(match.group(1)) for match in re.finditer(r"(\d+)\s*페이지", capture_request)}
    pages.update(
        int(match.group(1))
        for match in re.finditer(r"\bp\s*\.?\s*(\d+)\b", capture_request, flags=re.IGNORECASE)
    )
    return {page for page in pages if page > 0}


def _select_capture_block_ids_by_keywords(
    candidates: list[dict[str, Any]],
    capture_request: str,
) -> list[str]:
    """Rule-based fallback selector for capture targets."""
    request_text = capture_request.lower()
    request_tokens = _tokenize_capture_request(capture_request)
    requested_pages = _extract_requested_pages(capture_request)

    # Fast path: explicit "all tables".
    if re.search(r"(전체|모든).*(표|테이블)|(표|테이블).*(전체|모든)", request_text):
        ids = [
            str(candidate["block_id"])
            for candidate in candidates
            if str(candidate.get("category")) == "table"
        ]
        return ids[:DEFAULT_CAPTURE_SELECTOR_MAX_OUTPUT]

    scored: list[tuple[int, int, str]] = []
    for candidate in candidates:
        block_id = str(candidate["block_id"])
        category = str(candidate.get("category", ""))
        page = int(candidate.get("page", 0) or 0)
        preview = str(candidate.get("text_preview", "")).lower()

        score = 0
        if requested_pages and page in requested_pages:
            score += 8
        if "표" in request_text or "테이블" in request_text:
            if category == "table":
                score += 8
        if "문제" in request_text and category in {"paragraph", "list", "heading1"}:
            score += 4
        for token in request_tokens:
            if token in preview:
                score += 3
        if score > 0:
            scored.append((score, page, block_id))

    scored.sort(key=lambda item: (-item[0], item[1], item[2]))
    selected_ids: list[str] = []
    for _, _, block_id in scored:
        if block_id not in selected_ids:
            selected_ids.append(block_id)
        if len(selected_ids) >= DEFAULT_CAPTURE_SELECTOR_MAX_OUTPUT:
            break
    return selected_ids


def _select_capture_block_ids_by_chat(
    candidates: list[dict[str, Any]],
    capture_request: str,
    upstage_api_key: str,
) -> tuple[list[str], str]:
    """
    LLM selector: choose the exact element IDs that satisfy a user capture request.

    Returns (selected_ids, reason). Empty IDs means no match or selector failure.
    """
    if not candidates:
        return [], "No capture candidates available."

    max_candidates = int(
        os.getenv("RFP_CAPTURE_SELECTOR_MAX_CANDIDATES", str(DEFAULT_CAPTURE_SELECTOR_MAX_CANDIDATES))
    )
    max_candidates = max(10, max_candidates)
    shown_candidates = candidates[:max_candidates]

    candidate_lines = [
        (
            f"id={candidate['block_id']} | page={candidate['page']} | "
            f"category={candidate['category']} | text={candidate['text_preview']}"
        )
        for candidate in shown_candidates
    ]
    candidate_blob = "\n".join(candidate_lines)

    schema = {
        "name": "capture_selector_schema",
        "schema": {
            "type": "object",
            "properties": {
                "element_ids": {"type": "array", "items": {"type": "string"}},
                "reason": {"type": "string"},
            },
            "required": ["element_ids", "reason"],
            "additionalProperties": False,
        },
        "strict": True,
    }
    model_name = os.getenv("UPSTAGE_CAPTURE_SELECTOR_MODEL", os.getenv("UPSTAGE_CHAT_MODEL", "solar-pro3"))
    headers = {
        "Authorization": f"Bearer {upstage_api_key}",
        "Content-Type": "application/json",
    }
    user_prompt = (
        f"사용자 요청: {capture_request}\n\n"
        "아래 후보 요소들 중 요청과 직접적으로 일치하는 요소의 id만 고르세요. "
        "일치 요소가 없으면 element_ids를 빈 배열로 반환하세요.\n\n"
        "후보 목록:\n"
        f"{candidate_blob}"
    )
    strict_payload = {
        "model": model_name,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a strict selector for document capture blocks. "
                    "Return JSON only. Select only IDs that clearly match the user request."
                ),
            },
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": schema["name"],
                "schema": schema["schema"],
                "strict": True,
            },
        },
    }
    fallback_payload = {
        "model": model_name,
        "messages": strict_payload["messages"],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }

    try:
        response = requests.post(
            SOLAR_CHAT_URL,
            headers=headers,
            json=strict_payload,
            timeout=120,
        )
        if response.status_code != 200:
            response = requests.post(
                SOLAR_CHAT_URL,
                headers=headers,
                json=fallback_payload,
                timeout=120,
            )
        payload = _parse_response_json(response, "Upstage Capture Selector")
        raw = _extract_chat_content(payload)
        if not raw:
            return [], "Selector returned empty content."
        parsed = json.loads(raw)
        raw_ids = parsed.get("element_ids") if isinstance(parsed, dict) else None
        reason = str(parsed.get("reason", "")).strip() if isinstance(parsed, dict) else ""
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Capture selector chat failed: %s", exc)
        return [], f"Selector chat fallback due to error: {type(exc).__name__}"

    candidate_id_set = {str(candidate["block_id"]) for candidate in shown_candidates}
    selected_ids: list[str] = []
    if isinstance(raw_ids, list):
        for raw_id in raw_ids:
            block_id = str(raw_id).strip()
            if block_id in candidate_id_set and block_id not in selected_ids:
                selected_ids.append(block_id)

    if len(selected_ids) > DEFAULT_CAPTURE_SELECTOR_MAX_OUTPUT:
        selected_ids = selected_ids[:DEFAULT_CAPTURE_SELECTOR_MAX_OUTPUT]

    return selected_ids, reason or "Selected by Upstage chat selector."


def select_capture_block_ids(
    payload: dict[str, Any],
    categories: list[str],
    capture_request: str,
    upstage_api_key: str,
) -> dict[str, Any]:
    """
    Select capture target block IDs from parse elements based on user request text.

    Strategy:
    1) Upstage chat selector
    2) Keyword/rule fallback
    """
    normalized_request = capture_request.strip()
    if not normalized_request:
        return {
            "requested": "",
            "strategy": "none",
            "reason": "No capture request provided.",
            "candidate_count": 0,
            "selected_block_ids": [],
        }

    candidates = _extract_capture_candidates(payload, categories)
    if not candidates:
        return {
            "requested": normalized_request,
            "strategy": "none",
            "reason": "No candidates with base64 crops found in parse response.",
            "candidate_count": 0,
            "selected_block_ids": [],
        }

    selected_ids, reason = _select_capture_block_ids_by_chat(
        candidates=candidates,
        capture_request=normalized_request,
        upstage_api_key=upstage_api_key,
    )
    strategy = "upstage_chat"
    if not selected_ids:
        selected_ids = _select_capture_block_ids_by_keywords(
            candidates=candidates,
            capture_request=normalized_request,
        )
        strategy = "keyword_fallback"
        if not reason:
            reason = "Selected by keyword/rule fallback."

    request_text = normalized_request.lower()
    category_by_id = {str(candidate["block_id"]): str(candidate["category"]) for candidate in candidates}
    page_by_id = {
        str(candidate["block_id"]): int(candidate.get("page", 0) or 0)
        for candidate in candidates
    }
    preview_by_id = {
        str(candidate["block_id"]): str(candidate.get("text_preview", "")).lower()
        for candidate in candidates
    }

    has_table_intent = ("표" in request_text) or ("테이블" in request_text) or ("table" in request_text)
    has_non_table_intent = any(
        marker in request_text
        for marker in ("문제", "문장", "본문", "선택지", "정답", "paragraph", "list", "heading")
    )
    strict_table_only = has_table_intent and (
        "표만" in request_text
        or "테이블만" in request_text
        or "table only" in request_text
        or "only table" in request_text
    )

    # Guard 1: explicit page request must be respected.
    requested_pages = _extract_requested_pages(normalized_request)
    if selected_ids and requested_pages:
        page_filtered = [block_id for block_id in selected_ids if page_by_id.get(block_id) in requested_pages]
        if page_filtered != selected_ids:
            selected_ids = page_filtered
            strategy = f"{strategy}+page_guard"
            reason = f"{reason} (Filtered by requested pages: {sorted(requested_pages)}.)"

    # Guard 2: table intent without non-table intent should not return non-table elements.
    if selected_ids and (strict_table_only or (has_table_intent and not has_non_table_intent)):
        table_filtered = [block_id for block_id in selected_ids if category_by_id.get(block_id) == "table"]
        if table_filtered != selected_ids:
            selected_ids = table_filtered
            strategy = f"{strategy}+table_guard"
            reason = f"{reason} (Filtered to table elements for table-oriented request.)"

    # Guard 3: for content-keyword requests, reject hallucinated picks with no lexical overlap.
    request_tokens = _tokenize_capture_request(normalized_request)
    signal_tokens = {
        "표",
        "테이블",
        "table",
        "문제",
        "선택지",
        "정답",
        "배점",
        "본문",
        "문장",
        "캡처",
        "저장",
        "이미지",
        "only",
    }
    content_tokens = [token for token in request_tokens if token not in signal_tokens]
    if selected_ids and content_tokens and not requested_pages and not has_table_intent:
        global_hit = any(
            any(token in str(candidate.get("text_preview", "")).lower() for token in content_tokens)
            for candidate in candidates
        )
        if not global_hit:
            selected_ids = []
            strategy = f"{strategy}+no_match_guard"
            reason = f"{reason} (Dropped selection: no lexical overlap for content tokens.)"

    return {
        "requested": normalized_request,
        "strategy": strategy,
        "reason": reason,
        "candidate_count": len(candidates),
        "selected_block_ids": selected_ids,
    }


def parse_document_payload(
    file_path: Path,
    upstage_api_key: str,
    base64_categories: list[str] | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """
    Call Upstage parse API and return full payload.

    When base64_categories is provided, the API is asked to return element-level crops
    for those categories, along with coordinates.
    """
    mime_type = _detect_upload_mime_type(file_path)
    headers = {"Authorization": f"Bearer {upstage_api_key}"}
    requested_categories = [c for c in (base64_categories or []) if c]
    active_categories = requested_categories[:]

    while True:
        data = {
            "ocr": "auto",
            "output_formats": '["markdown","html"]',
        }
        fallback_data = {
            "ocr": "auto",
            "model": "document-parse",
        }

        if active_categories:
            encoded = json.dumps(active_categories, ensure_ascii=False)
            data["base64_encoding"] = encoded
            fallback_data["base64_encoding"] = encoded

        try:
            with file_path.open("rb") as binary_file:
                files = {"document": (file_path.name, binary_file, mime_type)}
                response = requests.post(
                    DOCUMENT_PARSE_URL,
                    headers=headers,
                    files=files,
                    data=data,
                    timeout=120,
                )
                if response.status_code != 200:
                    # Upstage console snippets may use this endpoint/shape.
                    binary_file.seek(0)
                    files = {"document": (file_path.name, binary_file, mime_type)}
                    response = requests.post(
                        DOCUMENT_PARSE_FALLBACK_URL,
                        headers=headers,
                        files=files,
                        data=fallback_data,
                        timeout=120,
                    )
        except requests.RequestException as exc:
            LOGGER.exception("Upstage Document Parse API request error")
            raise RuntimeError(f"Upstage Document Parse API request failed: {exc}") from exc

        if response.status_code == 400 and active_categories:
            # Some parse environments reject specific category labels.
            try:
                body = response.json()
            except Exception:  # noqa: BLE001
                body = {}
            message = (
                ((body.get("error") or {}).get("message"))
                if isinstance(body, dict)
                else ""
            ) or ""
            match = re.search(r"invalid value:\s*([A-Za-z0-9_-]+)", message)
            if match:
                invalid = match.group(1)
                if invalid in active_categories:
                    active_categories = [c for c in active_categories if c != invalid]
                    if active_categories:
                        continue
                    raise RuntimeError("All requested base64 categories are invalid.")

        payload = _parse_response_json(response, "Upstage Document Parse API")
        return payload, active_categories


def _extract_markdown_from_payload(payload: dict[str, Any]) -> str:
    """Extract markdown/plain text from parse payload."""
    markdown_text = payload.get("text")
    if not isinstance(markdown_text, str) or not markdown_text.strip():
        # Backward-compatible fallback for alternative parse response shapes.
        for candidate in (
            (payload.get("content") or {}).get("markdown"),
            (payload.get("content") or {}).get("text"),
            payload.get("content"),
            payload.get("markdown"),
            (payload.get("document") or {}).get("content"),
            (payload.get("result") or {}).get("content"),
            _html_to_text((payload.get("content") or {}).get("html", "")),
        ):
            if isinstance(candidate, str) and candidate.strip():
                markdown_text = candidate
                break

    if not isinstance(markdown_text, str) or not markdown_text.strip():
        # Last-resort extraction from elements list.
        elements = payload.get("elements")
        if isinstance(elements, list):
            chunks: list[str] = []
            for element in elements:
                if not isinstance(element, dict):
                    continue
                text = _extract_element_text(element.get("content"))
                if text:
                    chunks.append(text)
            if chunks:
                markdown_text = "\n\n".join(chunks)

    # Requirement explicitly asks to return the 'text' field.
    if not isinstance(markdown_text, str) or not markdown_text.strip():
        raise RuntimeError("Upstage Document Parse API response missing required 'text' field.")

    return markdown_text


def parse_document_markdown(file_path: Path, upstage_api_key: str) -> str:
    """
    Step 1: Parse HWP/HWPX/PDF into Markdown text using Upstage Document Parse API.

    Table-preserving output is requested with both markdown and html output formats.
    """
    payload, _ = parse_document_payload(file_path=file_path, upstage_api_key=upstage_api_key)
    return _extract_markdown_from_payload(payload)


def _write_capture_views(
    source_file: Path,
    captures: list[dict[str, Any]],
    output_dir: Path,
    requested_categories: list[str],
    used_categories: list[str],
) -> tuple[Path, Path]:
    """Write machine-readable and human-readable capture indexes."""
    captures_json_path = output_dir / "captures.json"
    captures_md_path = output_dir / "captures.md"

    captures_json_path.write_text(
        json.dumps(captures, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    lines = [
        f"# Captures: {source_file.name}",
        "",
        f"- Total captures: {len(captures)}",
        f"- Requested categories: {', '.join(requested_categories)}",
        f"- Used categories: {', '.join(used_categories)}",
        "",
    ]
    for item in captures:
        lines.append(
            f"## p.{item['page']} [{item['category']}] block `{item['block_id']}`"
        )
        if item["text_preview"]:
            lines.append(item["text_preview"])
            lines.append("")
        lines.append(f"Coordinates: `{item['coordinates']}`")
        lines.append(f"Image: `{item['image_path']}`")
        table_csv_path = item.get("table_csv_path")
        if isinstance(table_csv_path, str) and table_csv_path:
            lines.append(f"Table CSV: `{table_csv_path}`")
        table_json_path = item.get("table_json_path")
        if isinstance(table_json_path, str) and table_json_path:
            lines.append(f"Table JSON: `{table_json_path}`")
        lines.append("")
    captures_md_path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")

    return captures_json_path, captures_md_path


def extract_element_captures(
    payload: dict[str, Any],
    source_file: Path,
    output_dir: Path,
    categories: list[str] | None = None,
    text_pattern: str | None = None,
    used_categories: list[str] | None = None,
    selected_block_ids: set[str] | None = None,
    selection_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Decode element base64 crops from parse payload and write image captures to disk.

    Category `table` is always captured. For non-table categories, optional text_pattern
    can be used to keep only "question/problem-like" blocks.
    """
    selected_categories = categories[:] if categories else DEFAULT_CAPTURE_CATEGORIES[:]
    selected_set = set(selected_categories)
    active_used_categories = used_categories[:] if used_categories else selected_categories[:]

    output_dir.mkdir(parents=True, exist_ok=True)
    images_dir = output_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    tables_dir = output_dir / "tables"

    regex = re.compile(text_pattern) if text_pattern else None
    elements = payload.get("elements")
    if not isinstance(elements, list):
        raise RuntimeError("elements not found in parse response.")

    captures: list[dict[str, Any]] = []
    table_exports: list[dict[str, Any]] = []
    for element_index, element in enumerate(elements):
        if not isinstance(element, dict):
            continue

        category = str(element.get("category", "unknown"))
        if category not in selected_set:
            continue

        block_id = str(element.get("id", f"idx_{element_index}"))
        if selected_block_ids is not None and block_id not in selected_block_ids:
            continue

        text = _extract_element_text(element.get("content"))
        if category != "table" and regex is not None and not regex.search(text):
            continue

        base64_value = element.get("base64_encoding")
        if not isinstance(base64_value, str) or not base64_value.strip():
            continue

        try:
            raw = base64.b64decode(_normalize_b64(base64_value), validate=False)
        except Exception:  # noqa: BLE001
            continue
        if not raw:
            continue

        page = int(element.get("page", 0) or 0)
        safe_block_id = _safe_fragment(block_id)
        ext = _detect_image_ext(raw)
        image_name = f"p{page:03d}_{category}_{safe_block_id}.{ext}"
        image_path = images_dir / image_name
        image_path.write_bytes(raw)

        capture_item: dict[str, Any] = {
            "file": source_file.name,
            "page": page,
            "block_id": block_id,
            "category": category,
            "coordinates": element.get("coordinates"),
            "text_preview": text[:240],
            "image_path": str(image_path),
        }

        if category == "table":
            tables_dir.mkdir(parents=True, exist_ok=True)
            table_export = _export_table_capture_files(
                text=text,
                page=page,
                block_id=block_id,
                tables_dir=tables_dir,
            )
            if table_export:
                capture_item["table_csv_path"] = table_export["csv_path"]
                capture_item["table_json_path"] = table_export["json_path"]
                table_exports.append(table_export)

        captures.append(capture_item)

    captures_json_path, captures_md_path = _write_capture_views(
        source_file=source_file,
        captures=captures,
        output_dir=output_dir,
        requested_categories=selected_categories,
        used_categories=active_used_categories,
    )
    result: dict[str, Any] = {
        "capture_count": len(captures),
        "used_base64_categories": active_used_categories,
        "captures_json": str(captures_json_path),
        "captures_markdown": str(captures_md_path),
        "captures": captures,
        "table_export_count": len(table_exports),
        "table_exports": table_exports,
    }
    if selected_block_ids is not None:
        result["selected_block_ids"] = sorted(selected_block_ids)
        result["selection_applied"] = True
    if selection_metadata:
        result["selection"] = selection_metadata
    return result


def capture_document_regions(
    file_path: str,
    output_dir: str,
    categories: list[str] | None = None,
    text_pattern: str | None = DEFAULT_CAPTURE_TEXT_PATTERN,
    capture_request: str | None = None,
) -> dict[str, Any]:
    """Public utility: capture table/problem/requested regions as images."""
    validated_file = _validate_file_path(file_path)
    upstage_api_key = _get_required_env("UPSTAGE_API_KEY")
    selected_categories = categories[:] if categories else DEFAULT_CAPTURE_CATEGORIES[:]

    payload, used_categories = parse_document_payload(
        file_path=validated_file,
        upstage_api_key=upstage_api_key,
        base64_categories=selected_categories,
    )
    target_dir = Path(output_dir).expanduser().resolve() / validated_file.stem
    selection_metadata: dict[str, Any] | None = None
    selected_block_ids: set[str] | None = None
    effective_text_pattern = text_pattern
    if capture_request and capture_request.strip():
        selection_metadata = select_capture_block_ids(
            payload=payload,
            categories=selected_categories,
            capture_request=capture_request,
            upstage_api_key=upstage_api_key,
        )
        selected_block_ids = set(selection_metadata.get("selected_block_ids", []))
        # Request-driven selection takes precedence over regex filtering.
        effective_text_pattern = None

    return extract_element_captures(
        payload=payload,
        source_file=validated_file,
        output_dir=target_dir,
        categories=selected_categories,
        text_pattern=effective_text_pattern,
        used_categories=used_categories,
        selected_block_ids=selected_block_ids,
        selection_metadata=selection_metadata,
    )


def _extract_chat_content(payload: dict[str, Any]) -> str:
    """Get assistant content from chat completion payload."""
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        return ""
    first_choice = choices[0]
    if not isinstance(first_choice, dict):
        return ""
    message = first_choice.get("message")
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    if isinstance(content, str):
        return content.strip()
    return ""


def _validate_risk_payload(payload: dict[str, Any]) -> None:
    """Validate extracted payload against the required output schema."""
    allowed_recommendations = {"Go", "No-Go"}
    allowed_categories = {"Qualification", "Personnel", "Legal"}

    recommendation = payload.get("go_no_go_recommendation")
    if recommendation not in allowed_recommendations:
        raise RuntimeError(
            "Invalid go_no_go_recommendation. Expected one of: Go, No-Go."
        )

    risk_factors = payload.get("risk_factors")
    if not isinstance(risk_factors, list):
        raise RuntimeError("risk_factors must be a list.")

    for index, factor in enumerate(risk_factors):
        if not isinstance(factor, dict):
            raise RuntimeError(f"risk_factors[{index}] must be an object.")

        required_keys = {"category", "content", "page_or_reference"}
        missing_keys = required_keys - set(factor.keys())
        if missing_keys:
            raise RuntimeError(
                f"risk_factors[{index}] missing required fields: {sorted(missing_keys)}"
            )

        category = factor.get("category")
        if category not in allowed_categories:
            raise RuntimeError(
                f"risk_factors[{index}].category must be one of {sorted(allowed_categories)}."
            )

        for key in ("content", "page_or_reference"):
            value = factor.get(key)
            if not isinstance(value, str) or not value.strip():
                raise RuntimeError(f"risk_factors[{index}].{key} must be a non-empty string.")


def extract_risk_factors(markdown_text: str, upstage_api_key: str) -> dict[str, Any]:
    """
    Step 2: Extract risk factors from Markdown using Upstage Solar Chat.
    """
    model_name = os.getenv("UPSTAGE_CHAT_MODEL", "solar-pro3")

    system_prompt = (
        "Analyze the provided public procurement RFP document (Markdown). "
        "Identify the following three risk factors and return them strictly in JSON format:\n"
        "1. Mandatory Qualifications (e.g., ISMS, GS certification, specific licenses)\n"
        "2. Personnel Requirements (e.g., mandatory on-site work, required number of senior engineers)\n"
        "3. Legal/Contractual Risks (e.g., excessive delay penalties, IP ownership clauses)"
    )

    # Strict JSON schema required by the project prompt.
    json_schema = {
        "name": "rfp_risk_schema",
        "schema": {
            "type": "object",
            "properties": {
                "go_no_go_recommendation": {"type": "string", "enum": ["Go", "No-Go"]},
                "risk_factors": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "category": {
                                "type": "string",
                                "enum": ["Qualification", "Personnel", "Legal"],
                            },
                            "content": {"type": "string"},
                            "page_or_reference": {"type": "string"},
                        },
                        "required": ["category", "content", "page_or_reference"],
                        "additionalProperties": False,
                    },
                },
            },
            "required": ["go_no_go_recommendation", "risk_factors"],
            "additionalProperties": False,
        },
        "strict": True,
    }

    headers = {
        "Authorization": f"Bearer {upstage_api_key}",
        "Content-Type": "application/json",
    }

    strict_payload = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": markdown_text},
        ],
        "temperature": 0,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": json_schema["name"],
                "schema": json_schema["schema"],
                "strict": True,
            },
        },
    }
    fallback_payload = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": (
                    f"{markdown_text}\n\n"
                    "Return only valid JSON matching this schema exactly:\n"
                    f"{json.dumps(json_schema['schema'], ensure_ascii=False)}"
                ),
            },
        ],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }

    try:
        response = requests.post(
            SOLAR_CHAT_URL,
            headers=headers,
            json=strict_payload,
            timeout=120,
        )
        if response.status_code != 200:
            # Fallback for environments where json_schema response_format is unsupported.
            response = requests.post(
                SOLAR_CHAT_URL,
                headers=headers,
                json=fallback_payload,
                timeout=120,
            )
    except requests.RequestException as exc:
        LOGGER.exception("Upstage Chat API request error")
        raise RuntimeError(f"Upstage Chat API request failed: {exc}") from exc

    payload = _parse_response_json(response, "Upstage Chat API")
    raw = _extract_chat_content(payload)
    if not raw:
        raise RuntimeError("Upstage Chat API returned empty structured output.")

    try:
        extracted = json.loads(raw)
    except json.JSONDecodeError as exc:
        LOGGER.exception("Upstage structured output JSON decode error")
        raise RuntimeError(f"Upstage Chat API returned invalid JSON: {exc}") from exc

    if not isinstance(extracted, dict):
        raise RuntimeError("Upstage Chat API returned malformed risk extraction payload.")
    _validate_risk_payload(extracted)

    return extracted


def _build_groundedness_answer(risk_result: dict[str, Any]) -> str:
    """Join risk summary strings for groundedness verification input."""
    risk_factors = risk_result.get("risk_factors", [])
    if not isinstance(risk_factors, list):
        return ""

    lines: list[str] = []
    for item in risk_factors:
        if isinstance(item, dict):
            content = item.get("content")
            if isinstance(content, str) and content.strip():
                lines.append(content.strip())
    return "\n".join(lines)


def _truncate_context(markdown_text: str) -> str:
    """
    Truncate context for groundedness API if document is too long.

    This keeps implementation simple while satisfying the chunk/truncation requirement.
    """
    max_chars = int(os.getenv("GROUNDEDNESS_MAX_CONTEXT_CHARS", "15000"))
    if len(markdown_text) <= max_chars:
        return markdown_text
    return markdown_text[:max_chars]


def _read_groundedness_label(payload: dict[str, Any]) -> str:
    """Normalize groundedness label across potential response shapes."""
    candidates = [
        payload.get("groundedness"),
        payload.get("result"),
        (payload.get("data") or {}).get("groundedness"),
        (payload.get("result") or {}).get("groundedness"),
    ]
    for candidate in candidates:
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip().lower()
    return ""


def _check_groundedness_with_chat_fallback(
    markdown_text: str,
    risk_result: dict[str, Any],
    upstage_api_key: str,
) -> bool:
    """
    Fallback groundedness check using Upstage Chat when dedicated endpoint is unavailable.
    """
    model_name = os.getenv("UPSTAGE_CHAT_MODEL", "solar-pro3")
    headers = {
        "Authorization": f"Bearer {upstage_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model_name,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a strict factuality checker. "
                    "Given CONTEXT and ANSWER, decide if every claim in ANSWER is directly "
                    "supported by CONTEXT. Return only JSON with a single key "
                    "'groundedness' whose value is either 'grounded' or 'notGrounded'."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"CONTEXT:\n{_truncate_context(markdown_text)}\n\n"
                    f"ANSWER:\n{_build_groundedness_answer(risk_result)}"
                ),
            },
        ],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }

    try:
        response = requests.post(
            SOLAR_CHAT_URL,
            headers=headers,
            json=payload,
            timeout=120,
        )
    except requests.RequestException as exc:
        LOGGER.exception("Upstage Chat fallback request error")
        raise RuntimeError(f"Upstage Chat fallback request failed: {exc}") from exc

    parsed = _parse_response_json(response, "Upstage Chat fallback")
    raw = _extract_chat_content(parsed)
    if not raw:
        raise RuntimeError("Upstage Chat fallback returned empty response content.")

    try:
        result = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Upstage Chat fallback returned invalid JSON: {exc}") from exc

    groundedness = _read_groundedness_label(result)
    return groundedness == "grounded"


def check_groundedness(
    markdown_text: str,
    risk_result: dict[str, Any],
    upstage_api_key: str,
) -> bool:
    """
    Step 3: Verify extracted risk summaries are grounded in the original context.
    """
    headers = {
        "Authorization": f"Bearer {upstage_api_key}",
        "Content-Type": "application/json",
    }
    body = {
        "context": _truncate_context(markdown_text),
        "answer": _build_groundedness_answer(risk_result),
    }

    try:
        response = requests.post(
            GROUNDEDNESS_CHECK_URL,
            headers=headers,
            json=body,
            timeout=120,
        )
    except requests.RequestException as exc:
        LOGGER.exception("Upstage Groundedness Check API request error")
        raise RuntimeError(f"Upstage Groundedness Check API request failed: {exc}") from exc

    if response.status_code == 404:
        if _is_truthy_env(GROUNDEDNESS_CHAT_FALLBACK_ENV):
            LOGGER.warning(
                "Upstage Groundedness Check endpoint not found. "
                "Using chat fallback because %s is enabled.",
                GROUNDEDNESS_CHAT_FALLBACK_ENV,
            )
            return _check_groundedness_with_chat_fallback(
                markdown_text=markdown_text,
                risk_result=risk_result,
                upstage_api_key=upstage_api_key,
            )
        raise RuntimeError(
            "Upstage Groundedness Check endpoint not found (HTTP 404). "
            f"Set {GROUNDEDNESS_CHAT_FALLBACK_ENV}=1 only for local fallback mode."
        )

    payload = _parse_response_json(response, "Upstage Groundedness Check API")
    groundedness = _read_groundedness_label(payload)
    return groundedness == "grounded"


def _dummy_result() -> dict[str, Any]:
    """Offline output for local verification without external API calls."""
    return {
        "go_no_go_recommendation": "No-Go",
        "risk_factors": [
            {
                "category": "Qualification",
                "content": "RFP requires ISMS and GS certifications not currently held by the bidder.",
                "page_or_reference": "Section 3.2",
            },
            {
                "category": "Personnel",
                "content": "At least three senior engineers are required for full-time on-site assignment.",
                "page_or_reference": "Section 4.1",
            },
            {
                "category": "Legal",
                "content": "Delay penalties are uncapped and source IP ownership is transferred to the issuer.",
                "page_or_reference": "Section 7.4",
            },
        ],
        "is_fact_checked": True,
    }


def run_rfp_scanner(
    file_path: str,
    capture_output_dir: str | None = None,
    capture_request: str | None = None,
) -> dict[str, Any]:
    """
    Orchestrator: run Step 1 -> Step 2 -> Step 3 and return final JSON output.

    If capture_output_dir is provided, element-level image captures (tables / question-like
    blocks) are also generated from parse coordinates + base64 crops.
    """
    # Optional local mode to demonstrate output format without live API calls.
    if os.getenv("RFP_SCANNER_DUMMY", "0") == "1":
        return _dummy_result()

    validated_file = _validate_file_path(file_path)
    upstage_api_key = _get_required_env("UPSTAGE_API_KEY")
    capture_categories: list[str] | None = None
    if capture_output_dir:
        capture_categories = DEFAULT_CAPTURE_CATEGORIES[:]

    payload, used_categories = parse_document_payload(
        file_path=validated_file,
        upstage_api_key=upstage_api_key,
        base64_categories=capture_categories,
    )
    markdown_text = _extract_markdown_from_payload(payload)
    risk_result = extract_risk_factors(markdown_text, upstage_api_key)
    is_grounded = check_groundedness(markdown_text, risk_result, upstage_api_key)

    final_result: dict[str, Any] = {
        "go_no_go_recommendation": risk_result["go_no_go_recommendation"],
        "risk_factors": risk_result["risk_factors"],
        "is_fact_checked": is_grounded,
    }
    if capture_output_dir:
        capture_dir = Path(capture_output_dir).expanduser().resolve() / validated_file.stem
        selection_metadata: dict[str, Any] | None = None
        selected_block_ids: set[str] | None = None
        capture_pattern = os.getenv("RFP_CAPTURE_TEXT_PATTERN", DEFAULT_CAPTURE_TEXT_PATTERN)
        if capture_request and capture_request.strip():
            selection_metadata = select_capture_block_ids(
                payload=payload,
                categories=capture_categories or DEFAULT_CAPTURE_CATEGORIES,
                capture_request=capture_request,
                upstage_api_key=upstage_api_key,
            )
            selected_block_ids = set(selection_metadata.get("selected_block_ids", []))
            capture_pattern = None

        final_result["captures"] = extract_element_captures(
            payload=payload,
            source_file=validated_file,
            output_dir=capture_dir,
            categories=capture_categories,
            text_pattern=capture_pattern,
            used_categories=used_categories,
            selected_block_ids=selected_block_ids,
            selection_metadata=selection_metadata,
        )
    return final_result
