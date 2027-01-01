#!/usr/bin/env python3
"""Validate the installed rust-* skill front doors and wiring.

Run before committing. Checks:
  1. each rust-* skill's SKILL.md frontmatter has a matching name and a
     description of at most 1024 characters;
  2. every markdown link and relative backticked path in rust-* Markdown
     resolves to a real file (inline code is excluded from markdown-link
     scanning, so rustdoc examples such as `[text](Self::method)` pass);
  3. no vault-only personal note name survives in prose (HTML provenance
     comments are ignored);
  4. rust-* entries in index.json point at existing skills and whereToLook
     paths.

Maintenance script; consuming agents never run it.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
SKILLS = HERE.parents[1]
sys.path.insert(0, str(HERE))
from vendor_cleanup import FORBIDDEN_REFS  # noqa: E402

FENCE_RE = re.compile(r"^\s*(```|~~~)")
INLINE_RE = re.compile(r"`([^`\n]+)`")
LINK_RE = re.compile(r"\]\(([^)\s]+)\)")
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
FORBIDDEN_RES = [
    re.compile(rf"(?<![a-z0-9-]){re.escape(ref)}(?![a-z0-9-])")
    for ref in FORBIDDEN_REFS
]
# Public-repo hygiene: local vault checkout locations must not be named;
# the provenance headers link the vault by its GitHub URL instead.
PERSONAL_PATH_RES = [re.compile(r"~/Projects/")]

errors: list[str] = []


def prose_lines(text: str):
    in_fence = False
    for line in text.splitlines():
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if not in_fence:
            yield line


def inline_code(text: str):
    for line in prose_lines(text):
        for m in INLINE_RE.finditer(line):
            yield m.group(1)


def check_frontmatter(path: Path, expected: str | None = None) -> None:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        errors.append(f"{path}: missing frontmatter")
        return
    end = text.find("\n---", 4)
    if end == -1:
        errors.append(f"{path}: unterminated frontmatter")
        return
    fm = text[4:end]
    name = re.search(r"^name:\s*(.+)$", fm, re.M)
    desc = re.search(r"^description:\s*(.+)$", fm, re.M)
    if not name or not name.group(1).strip():
        errors.append(f"{path}: missing name")
    elif expected is not None and name.group(1).strip() != expected:
        errors.append(f"{path}: name {name.group(1).strip()!r} != directory {expected!r}")
    if not desc or not desc.group(1).strip():
        errors.append(f"{path}: missing description")
    elif len(desc.group(1).strip()) > 1024:
        errors.append(f"{path}: description exceeds 1024 chars")


def check_links(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    # markdown links: scan prose with inline code removed
    for line in prose_lines(text):
        stripped = INLINE_RE.sub("", line)
        for m in LINK_RE.finditer(stripped):
            target = m.group(1)
            if target.startswith(("http://", "https://", "#", "mailto:")):
                continue
            if not (path.parent / target).resolve().exists():
                errors.append(f"{path}: broken markdown link {target}")
    # relative backticked paths
    for token in inline_code(text):
        t = token.strip()
        if not t or len(t.split()) > 1:
            continue
        looks_relative = t.startswith(("../", "./")) or (
            t.endswith(".md")
            and t.startswith(("references/", "extras/", "idioms/",
                              "patterns/", "architecture/")))
        if not looks_relative:
            continue
        if not (path.parent / t).resolve().exists():
            errors.append(f"{path}: broken relative path {t}")
    # vault-only references in prose (provenance comments ignored)
    prose = COMMENT_RE.sub("", text)
    for rx in FORBIDDEN_RES:
        if rx.search(prose):
            errors.append(f"{path}: vault-only reference {rx.pattern}")
    # personal checkout paths anywhere (comments included)
    for rx in PERSONAL_PATH_RES:
        if rx.search(text):
            errors.append(f"{path}: personal home path ({rx.pattern})")


def main() -> int:
    skills = sorted(p for p in SKILLS.glob("rust-*") if p.is_dir())
    if len(skills) != 6:
        errors.append(f"expected 6 rust-* skills, found {len(skills)}")
    for skill in skills:
        check_frontmatter(skill / "SKILL.md", skill.name)
        for md in sorted(skill.rglob("*.md")):
            if md.name == "SKILL.md" and md.parent == skill:
                continue
            check_links(md)
        # SKILL.md itself also gets link/forbidden checks
        check_links(skill / "SKILL.md")

    try:
        index = json.loads((SKILLS / "index.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR index.json unreadable: {exc}")
        return 1
    for key, entry in index.get("entries", {}).items():
        if not key.startswith("rust-"):
            continue
        skill = SKILLS / key
        if not (skill / "SKILL.md").exists():
            errors.append(f"index.json: entry {key} has no SKILL.md")
            continue
        if len(entry.get("description", "")) > 1024:
            errors.append(f"index.json: {key} description exceeds 1024 chars")
        for rel in entry.get("whereToLook", []):
            if not (skill / rel).exists():
                errors.append(f"index.json: {key} whereToLook missing {rel}")

    print(f"checked {len(skills)} rust-* skills, {len(list(SKILLS.glob('rust-*/**/*.md')))} markdown files")
    for e in errors:
        print(f"ERROR {e}")
    print(f"{len(errors)} errors")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
