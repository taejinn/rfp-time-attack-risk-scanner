"""Create AI-friendly and human-readable document views from Upstage parse output."""

from __future__ import annotations

import argparse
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
            "Generate two parse views per document: "
            "1) human_readable.md, 2) ai_chunks.jsonl."
        )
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
        help="Maximum number of files to parse.",
    )
    parser.add_argument(
        "--output-dir",
        default=str(ROOT / "samples" / "parse_views_lite"),
        help="Output base directory.",
    )
    parser.add_argument(
        "--sleep-sec",
        type=float,
        default=1.0,
        help="Delay between API calls.",
    )
    parser.add_argument(
        "--chunk-max-chars",
        type=int,
        default=1200,
        help="Max chars per AI chunk.",
    )
    parser.add_argument(
        "--chunk-overlap-chars",
        type=int,
        default=240,
        help="Approx overlap chars between adjacent chunks.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Only print selected files.",
    )
    return parser


def _html_to_text(html: str) -> str:
    if not html:
        return ""
    text = re.sub(r"(?i)<br\\s*/?>", "\n", html)
    text = re.sub(r"(?i)</p\\s*>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = unescape(text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _select_files(source_dir: Path, manifest_path: Path, max_files: int) -> list[Path]:
    if manifest_path.exists():
        names = [
            line.strip()
            for line in manifest_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        selected = []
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


def _parse_payload(file_path: Path, upstage_api_key: str) -> dict[str, Any]:
    headers = {"Authorization": f"Bearer {upstage_api_key}"}
    mime_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    data = {
        "ocr": "auto",
        "output_formats": '["markdown","html"]',
    }
    fallback_data = {
        "ocr": "auto",
        "base64_encoding": "['table']",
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

    if response.status_code != 200:
        raise RuntimeError(
            f"Parse failed ({response.status_code}): {response.text[:400].strip()}"
        )

    payload = response.json()
    if not isinstance(payload, dict):
        raise RuntimeError("Parse response must be an object.")
    return payload


def _block_text_from_content(content: Any) -> str:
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
        converted = _html_to_text(html)
        if converted:
            return converted
    return ""


def _build_blocks(payload: dict[str, Any]) -> list[dict[str, Any]]:
    elements = payload.get("elements")
    blocks: list[dict[str, Any]] = []

    if isinstance(elements, list) and elements:
        for idx, element in enumerate(elements):
            if not isinstance(element, dict):
                continue
            text = _block_text_from_content(element.get("content"))
            if not text:
                continue
            block = {
                "block_id": str(element.get("id", idx)),
                "page": int(element.get("page", 0) or 0),
                "category": str(element.get("category", "unknown")),
                "text": text,
                "coordinates": element.get("coordinates"),
            }
            blocks.append(block)
        if blocks:
            return blocks

    content = payload.get("content") or {}
    fallback = _block_text_from_content(content)
    if fallback:
        return [
            {
                "block_id": "0",
                "page": 0,
                "category": "document",
                "text": fallback,
                "coordinates": None,
            }
        ]
    return []


def _build_toc(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    toc: list[dict[str, Any]] = []
    for block in blocks:
        category = block["category"].lower()
        text = block["text"].strip()
        is_heading = category.startswith("heading") or text.startswith("#")
        if not is_heading:
            continue
        title = re.sub(r"^#+\\s*", "", text).strip()
        if not title:
            continue
        toc.append(
            {
                "block_id": block["block_id"],
                "page": block["page"],
                "title": title[:160],
            }
        )
    return toc


def _build_human_markdown(file_name: str, blocks: list[dict[str, Any]]) -> str:
    toc = _build_toc(blocks)
    lines = [
        f"# Parsed View: {file_name}",
        "",
        "## Summary",
        f"- Total blocks: {len(blocks)}",
        f"- Total pages (observed): {len({b['page'] for b in blocks if b['page'] > 0})}",
        "",
    ]

    if toc:
        lines.append("## Quick Navigation")
        for item in toc:
            page_label = item["page"] if item["page"] > 0 else "unknown"
            lines.append(
                f"- p.{page_label} block `{item['block_id']}`: {item['title']}"
            )
        lines.append("")

    current_page: int | None = None
    for block in blocks:
        page = block["page"]
        if page != current_page:
            current_page = page
            page_label = page if page > 0 else "unknown"
            lines.append(f"## Page {page_label}")
            lines.append("")
        lines.append(f"### [{block['category']}] block `{block['block_id']}`")
        lines.append(block["text"])
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def _build_ai_chunks(
    file_name: str,
    blocks: list[dict[str, Any]],
    max_chars: int,
    overlap_chars: int,
) -> list[dict[str, Any]]:
    if not blocks:
        return []

    prepared: list[dict[str, Any]] = []
    for block in blocks:
        chunk_text = (
            f"[page={block['page']}|category={block['category']}|block={block['block_id']}]\n"
            f"{block['text']}"
        )
        prepared.append({**block, "_chunk_text": chunk_text, "_len": len(chunk_text)})

    chunks: list[dict[str, Any]] = []
    current: list[dict[str, Any]] = []
    current_len = 0

    def emit(group: list[dict[str, Any]]) -> None:
        if not group:
            return
        pages = sorted({b["page"] for b in group})
        categories = sorted({b["category"] for b in group})
        text = "\n\n".join(b["_chunk_text"] for b in group)
        chunks.append(
            {
                "chunk_id": f"{file_name}::chunk_{len(chunks)+1:03d}",
                "file": file_name,
                "page_span": [pages[0], pages[-1]] if pages else [0, 0],
                "pages": pages,
                "categories": categories,
                "block_ids": [b["block_id"] for b in group],
                "char_count": len(text),
                "text": text,
            }
        )

    for block in prepared:
        add_len = block["_len"] + (2 if current else 0)
        if current and (current_len + add_len > max_chars):
            emit(current)
            overlap: list[dict[str, Any]] = []
            overlap_len = 0
            for item in reversed(current):
                if overlap_len + item["_len"] > overlap_chars:
                    break
                overlap.insert(0, item)
                overlap_len += item["_len"]
            current = overlap
            current_len = sum(i["_len"] for i in current)

        current.append(block)
        current_len += add_len

    emit(current)
    return chunks


def main() -> None:
    args = build_cli().parse_args()
    api_key = os.getenv("UPSTAGE_API_KEY")

    source_dir = Path(args.source_dir)
    manifest_path = Path(args.manifest)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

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

    index_rows = []
    for idx, file_path in enumerate(selected, start=1):
        started = time.time()
        doc_dir = output_dir / file_path.stem
        doc_dir.mkdir(parents=True, exist_ok=True)
        try:
            payload = _parse_payload(file_path, api_key)
            blocks = _build_blocks(payload)
            if not blocks:
                raise RuntimeError("No parseable blocks extracted.")

            human_md = _build_human_markdown(file_path.name, blocks)
            chunks = _build_ai_chunks(
                file_name=file_path.name,
                blocks=blocks,
                max_chars=args.chunk_max_chars,
                overlap_chars=args.chunk_overlap_chars,
            )

            (doc_dir / "human_readable.md").write_text(human_md, encoding="utf-8")
            (doc_dir / "blocks.json").write_text(
                json.dumps(blocks, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            (doc_dir / "ai_chunks.jsonl").write_text(
                "\n".join(json.dumps(chunk, ensure_ascii=False) for chunk in chunks) + "\n",
                encoding="utf-8",
            )
            # Keep a compact raw snapshot for debugging.
            compact = {
                "api": payload.get("api"),
                "model": payload.get("model"),
                "usage": payload.get("usage"),
                "content_keys": list((payload.get("content") or {}).keys())
                if isinstance(payload.get("content"), dict)
                else [],
                "elements_count": len(payload.get("elements", []))
                if isinstance(payload.get("elements"), list)
                else 0,
            }
            (doc_dir / "parse_meta.json").write_text(
                json.dumps(compact, ensure_ascii=False, indent=2), encoding="utf-8"
            )

            row = {
                "file": file_path.name,
                "status": "ok",
                "elapsed_sec": round(time.time() - started, 3),
                "blocks": len(blocks),
                "chunks": len(chunks),
                "output_dir": str(doc_dir),
            }
        except Exception as exc:  # noqa: BLE001
            row = {
                "file": file_path.name,
                "status": "error",
                "elapsed_sec": round(time.time() - started, 3),
                "error": f"{type(exc).__name__}: {exc}",
            }

        index_rows.append(row)
        print(
            f"[{idx}/{len(selected)}] {row['status']} {file_path.name} "
            f"({row['elapsed_sec']}s)"
        )
        time.sleep(max(args.sleep_sec, 0.0))

    index_path = output_dir / "index.json"
    index_path.write_text(json.dumps(index_rows, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {
        "total_processed": len(index_rows),
        "ok": sum(1 for r in index_rows if r["status"] == "ok"),
        "error": sum(1 for r in index_rows if r["status"] != "ok"),
        "index_file": str(index_path),
    }
    summary_path = output_dir / "summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
