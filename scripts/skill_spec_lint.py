#!/usr/bin/env python3
"""Static lint for skill-guide compliance checks."""

from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL_FILES = sorted((ROOT / "skills").glob("**/SKILL.md")) + sorted(
    (ROOT / "platform_packages").glob("**/SKILL.md")
)

NAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
FRONTMATTER_PATTERN = re.compile(r"^---\n(.*?)\n---\n", re.DOTALL)
THIRD_PERSON_BANNED = [
    "i can",
    "i will",
    "i am",
    "i'm",
    "저는",
    "나는",
    "내가",
]
TRIGGER_HINTS = ["표", "캡처", "요약", "rfp", "capture", "table", "summary"]
API_KEY_HARDCODE_PATTERN = re.compile(r"\bup_[A-Za-z0-9]{10,}\b")
REFERENCE_LINK_PATTERN = re.compile(r"\[[^\]]+\]\((references/[^)]+)\)")
ABSOLUTE_PATH_PATTERN = re.compile(r"(/Users/|~/|~\\|[A-Za-z]:\\\\)")


def parse_frontmatter(text: str) -> dict[str, str]:
    match = FRONTMATTER_PATTERN.search(text)
    if not match:
        return {}
    blob = match.group(1)
    data: dict[str, str] = {}
    for line in blob.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        data[key.strip()] = value.strip().strip('"').strip("'")
    return data


def lint_file(path: Path) -> list[str]:
    issues: list[str] = []
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    skill_root = path.parent

    if len(lines) > 500:
        issues.append(f"{path}: SKILL.md exceeds 500 lines ({len(lines)}).")

    fm = parse_frontmatter(text)
    name = fm.get("name", "")
    desc = fm.get("description", "")

    if not name:
        issues.append(f"{path}: missing frontmatter name.")
    elif not NAME_PATTERN.fullmatch(name):
        issues.append(f"{path}: invalid name format `{name}`.")

    if not desc:
        issues.append(f"{path}: missing frontmatter description.")
    else:
        lower_desc = desc.lower()
        banned = [token for token in THIRD_PERSON_BANNED if token in lower_desc]
        if banned:
            issues.append(f"{path}: description should be third-person (contains {banned}).")

        trigger_hit = sum(1 for token in TRIGGER_HINTS if token in lower_desc)
        if trigger_hit < 2:
            issues.append(f"{path}: description should include trigger keywords (found {trigger_hit}).")

    if API_KEY_HARDCODE_PATTERN.search(text):
        issues.append(f"{path}: detected possible hardcoded API key token.")

    if ABSOLUTE_PATH_PATTERN.search(text):
        issues.append(f"{path}: contains absolute path pattern; use relative paths in SKILL.md.")

    if "scripts/run_scan.py" not in text:
        issues.append(f"{path}: execution command should use `scripts/run_scan.py`.")

    run_scan = skill_root / "scripts" / "run_scan.py"
    if not run_scan.exists():
        issues.append(f"{path}: missing script file `{run_scan}`.")

    for link in REFERENCE_LINK_PATTERN.findall(text):
        rel = link.removeprefix("references/")
        if "/" in rel:
            issues.append(f"{path}: reference link depth > 1 (`{link}`).")
            continue
        target = skill_root / link
        if not target.exists():
            issues.append(f"{path}: reference target missing (`{link}`).")

    return issues


def main() -> int:
    if not SKILL_FILES:
        print("No SKILL.md files found.")
        return 1

    all_issues: list[str] = []
    for file_path in SKILL_FILES:
        all_issues.extend(lint_file(file_path))

    if all_issues:
        print("Skill lint failed:")
        for item in all_issues:
            print(f"- {item}")
        return 1

    print(f"Skill lint passed for {len(SKILL_FILES)} files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
