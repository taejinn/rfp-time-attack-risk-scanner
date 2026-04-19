"""Extract element-level image captures (table/problem blocks) from Upstage parse API."""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import re
import time
from html import unescape
from pathlib import Path
from typing import Any

import requests


ROOT = Path(__file__).resolve().parent

DOCUMENT_PARSE_URL = "https://api.upstage.ai/v1/document-ai/document-parse"
DOCUMENT_PARSE_FALLBACK_URL = "https://api.upstage.ai/v1/document-digitization"


def build_cli() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Capture table/problem regions as images using Upstage element coordinates "
            "and base64-encoded element crops."
        )
    )
    parser.add_argument(
        "--source-dir",
        default=str(ROOT / "samples" / "hwp_bulk"),
        help="Directory containing source .hwp files.",
    )
    parser.add_argument(
        "--manifest",
        default=str(ROOT / "samples" / "hwp_bulk_manifest_small_20.txt"),
        help="Optional file list (one filename per line).",
    )
    parser.add_argument("--max-files", type=int, default=20, help="Max files to process.")
    parser.add_argument(
        "--output-dir",
        default=str(ROOT / "samples" / "captures_lite"),
        help="Output directory for captures.",
    )
    parser.add_argument(
        "--categories",
        default="table,paragraph,heading1,list",
        help="Comma-separated categories to request and capture.",
    )
    parser.add_argument(
        "--text-pattern",
        default=r"(?i)(^\s*문제\s*\d+|^\s*\d+[\.\)]\s+|^\s*q\s*\d+|배점|정답|선택지)",
        help=(
            "Regex for text-category capture filtering. "
            "Applied to non-table categories; table is always captured."
        ),
    )
    parser.add_argument(
        "--sleep-sec",
        type=float,
        default=1.2,
        help="Delay between API calls.",
    )
    parser.add_argument(
        "--retry-max",
        type=int,
        default=4,
        help="Maximum retries for 429 responses per document.",
    )
    parser.add_argument(
        "--retry-base-sec",
        type=float,
        default=3.0,
        help="Base backoff seconds for 429 retries.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Show selected files only.")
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


def _html_to_text(html: str) -> str:
    if not html:
        return ""
    text = re.sub(r"(?i)<br\\s*/?>", "\n", html)
    text = re.sub(r"(?i)</p\\s*>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = unescape(text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _element_text(content: Any) -> str:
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
    text = value.strip()
    if text.startswith("data:"):
        parts = text.split(",", 1)
        if len(parts) == 2:
            return parts[1]
    return text


def _detect_ext(data: bytes) -> str:
    if data.startswith(b"\x89PNG"):
        return "png"
    if data.startswith(b"\xFF\xD8\xFF"):
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return "bin"


def _parse_payload(
    file_path: Path,
    upstage_api_key: str,
    categories: list[str],
    retry_max: int,
    retry_base_sec: float,
) -> tuple[dict[str, Any], list[str]]:
    headers = {"Authorization": f"Bearer {upstage_api_key}"}
    mime_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    active_categories = categories[:]
    rate_limit_attempt = 0

    while True:
        base64_encoding_arg = json.dumps(active_categories, ensure_ascii=False)
        data = {
            "ocr": "auto",
            "output_formats": '["markdown","html"]',
            "base64_encoding": base64_encoding_arg,
        }
        fallback_data = {
            "ocr": "auto",
            "base64_encoding": base64_encoding_arg,
            "model": "document-parse",
        }

        with file_path.open("rb") as f:
            files = {"document": (file_path.name, f, mime_type)}
            response = requests.post(
                DOCUMENT_PARSE_URL,
                headers=headers,
                files=files,
                data=data,
                timeout=120,
            )
            if response.status_code != 200:
                f.seek(0)
                files = {"document": (file_path.name, f, mime_type)}
                response = requests.post(
                    DOCUMENT_PARSE_FALLBACK_URL,
                    headers=headers,
                    files=files,
                    data=fallback_data,
                    timeout=120,
                )

        if response.status_code == 429:
            rate_limit_attempt += 1
            if rate_limit_attempt > max(retry_max, 0):
                raise RuntimeError(
                    f"Parse failed (429): {response.text[:400].strip()}"
                )
            wait_sec = max(retry_base_sec, 0.1) * (2 ** (rate_limit_attempt - 1))
            time.sleep(wait_sec)
            continue

        if response.status_code == 400:
            try:
                err_obj = response.json()
            except Exception:
                err_obj = {}
            msg = (
                ((err_obj.get("error") or {}).get("message"))
                if isinstance(err_obj, dict)
                else ""
            ) or ""
            m = re.search(r"invalid value:\s*([A-Za-z0-9_-]+)", msg)
            if m:
                invalid = m.group(1)
                if invalid in active_categories:
                    active_categories = [c for c in active_categories if c != invalid]
                    if active_categories:
                        continue
                    raise RuntimeError("All requested base64 categories are invalid.")

        if response.status_code != 200:
            raise RuntimeError(
                f"Parse failed ({response.status_code}): {response.text[:400].strip()}"
            )
        payload = response.json()
        if not isinstance(payload, dict):
            raise RuntimeError("Parse response must be an object.")
        return payload, active_categories


def main() -> None:
    args = build_cli().parse_args()
    api_key = os.getenv("UPSTAGE_API_KEY")

    source_dir = Path(args.source_dir)
    manifest_path = Path(args.manifest)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    categories = [c.strip() for c in args.categories.split(",") if c.strip()]
    pattern = re.compile(args.text_pattern) if args.text_pattern else None

    selected = _select_files(source_dir, manifest_path, args.max_files)
    if not selected:
        raise RuntimeError("No files selected.")

    print(f"selected_files={len(selected)}")
    for path in selected:
        print(path.name)
    if args.dry_run:
        return
    if not api_key:
        raise ValueError("Missing required environment variable: UPSTAGE_API_KEY")

    all_rows: list[dict[str, Any]] = []
    doc_index: list[dict[str, Any]] = []

    for idx, file_path in enumerate(selected, start=1):
        started = time.time()
        doc_dir = output_dir / file_path.stem
        images_dir = doc_dir / "images"
        doc_dir.mkdir(parents=True, exist_ok=True)
        images_dir.mkdir(parents=True, exist_ok=True)

        try:
            payload, used_categories = _parse_payload(
                file_path=file_path,
                upstage_api_key=api_key,
                categories=categories,
                retry_max=args.retry_max,
                retry_base_sec=args.retry_base_sec,
            )
            elements = payload.get("elements")
            if not isinstance(elements, list):
                raise RuntimeError("elements not found in parse response.")

            captures: list[dict[str, Any]] = []
            for element in elements:
                if not isinstance(element, dict):
                    continue

                category = str(element.get("category", "unknown"))
                if category not in categories:
                    continue

                text = _element_text(element.get("content"))
                if category != "table" and pattern is not None and not pattern.search(text):
                    continue

                b64 = element.get("base64_encoding")
                if not isinstance(b64, str) or not b64.strip():
                    continue

                try:
                    raw = base64.b64decode(_normalize_b64(b64), validate=False)
                except Exception:
                    continue
                if not raw:
                    continue

                page = int(element.get("page", 0) or 0)
                block_id = str(element.get("id", len(captures)))
                ext = _detect_ext(raw)
                image_name = f"p{page:03d}_{category}_{block_id}.{ext}"
                image_path = images_dir / image_name
                image_path.write_bytes(raw)

                row = {
                    "file": file_path.name,
                    "page": page,
                    "block_id": block_id,
                    "category": category,
                    "coordinates": element.get("coordinates"),
                    "text_preview": text[:240],
                    "image_path": str(image_path),
                }
                captures.append(row)
                all_rows.append(row)

            # Human-friendly index for this document.
            md_lines = [
                f"# Captures: {file_path.name}",
                "",
                f"- Total captures: {len(captures)}",
                f"- Requested categories: {', '.join(categories)}",
                f"- Used categories: {', '.join(used_categories)}",
                "",
            ]
            for c in captures:
                md_lines.append(
                    f"## p.{c['page']} [{c['category']}] block `{c['block_id']}`"
                )
                if c["text_preview"]:
                    md_lines.append(c["text_preview"])
                    md_lines.append("")
                md_lines.append(f"Coordinates: `{c['coordinates']}`")
                md_lines.append(f"Image: `{c['image_path']}`")
                md_lines.append("")
            (doc_dir / "captures.md").write_text("\n".join(md_lines).strip() + "\n", encoding="utf-8")
            (doc_dir / "captures.json").write_text(
                json.dumps(captures, ensure_ascii=False, indent=2), encoding="utf-8"
            )

            doc_index.append(
                {
                    "file": file_path.name,
                    "status": "ok",
                    "elapsed_sec": round(time.time() - started, 3),
                    "capture_count": len(captures),
                    "used_categories": used_categories,
                    "doc_dir": str(doc_dir),
                }
            )
            print(
                f"[{idx}/{len(selected)}] ok {file_path.name} "
                f"(captures={len(captures)}, {round(time.time()-started,3)}s)"
            )
        except Exception as exc:  # noqa: BLE001
            doc_index.append(
                {
                    "file": file_path.name,
                    "status": "error",
                    "elapsed_sec": round(time.time() - started, 3),
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
            print(
                f"[{idx}/{len(selected)}] error {file_path.name} "
                f"({round(time.time()-started,3)}s): {type(exc).__name__}: {exc}"
            )

        time.sleep(max(args.sleep_sec, 0.0))

    index_path = output_dir / "index.json"
    index_path.write_text(json.dumps(doc_index, ensure_ascii=False, indent=2), encoding="utf-8")

    captures_jsonl = output_dir / "all_captures.jsonl"
    captures_jsonl.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in all_rows) + "\n",
        encoding="utf-8",
    )

    summary = {
        "total_documents": len(doc_index),
        "ok_documents": sum(1 for d in doc_index if d["status"] == "ok"),
        "error_documents": sum(1 for d in doc_index if d["status"] != "ok"),
        "total_captures": len(all_rows),
        "output_dir": str(output_dir),
        "index_file": str(index_path),
        "captures_jsonl": str(captures_jsonl),
    }
    summary_path = output_dir / "summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
