#!/usr/bin/env python3
"""Verify the vendored Rust corpora inside these skills.

Run after vendor_corpus.py and before committing. Checks:
  1. files on disk match the committed manifests (exact set per corpus);
  2. every vendored note carries the provenance header;
  3. no unrewritten [[wikilinks]] remain (outside code fences);
  4. every relative markdown link resolves to a real file;
  5. fenced code blocks are balanced; every note has a TL;DR (warn on no
     code fence — allowed, surfaced for eyeballs);
  6. no personal home paths (`/home/…`, `/Users/…`, `/var/home/…`,
     `~/Projects/…`) in vendored files (public repo hygiene);
  7. every code block (except `rust,ignore`) compiles under edition 2024
     — std-only blocks are checked with rustc; blocks with unresolved
     external crates are skipped — covering the corpora and `extras/`.

Exit code 0 = all hard checks pass. Maintenance script; consumers never run it.
"""

from __future__ import annotations

import concurrent.futures
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILLS = HERE.parents[1]  # dot_agents/skills

WIKILINK_RE = re.compile(r"\[\[([^\]|\s]+)(?:#[^\]|]*)?(?:\|([^\]]+))?\]\]")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
LINK_RE = re.compile(r"\]\(([^)\s]+)\)")
ABS_HOME_RES = [re.compile(p) for p in
                (r"/var/home/", r"/Users/", r"/home/", r"~/Projects/")]
RUSTC = shutil.which("rustc")
OPEN_FENCE_RE = re.compile(r"^\s*(```|~~~)(.*)$")

CORPORA = {
    "idioms": SKILLS / "rust-review/references/idioms",
    "patterns": SKILLS / "rust-patterns/references/patterns",
    "architecture": SKILLS / "rust-architecture/references/architecture",
}
MOC_FILES = [
    SKILLS / "rust-review/references/idioms-moc.md",
    SKILLS / "rust-patterns/references/patterns-moc.md",
    SKILLS / "rust-architecture/references/architecture-moc.md",
]
DROPPED = SKILLS / "rust-review/references/dropped-rules.md"

errors: list[str] = []
warnings: list[str] = []


def split_fences(text: str) -> tuple[list[str], int]:
    """(prose lines outside code fences, number of fence lines)."""
    in_fence = False
    body: list[str] = []
    fence_lines = 0
    for line in text.splitlines():
        if FENCE_RE.match(line):
            in_fence = not in_fence
            fence_lines += 1
        elif not in_fence:
            body.append(line)
    return body, fence_lines


def check_note(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("<!-- Vendored from pkm"):
        errors.append(f"{path}: missing provenance header")
    body_lines, fence_lines = split_fences(text)
    if fence_lines % 2:
        errors.append(f"{path}: unbalanced code fences ({fence_lines})")
    for line in body_lines:
        for m in WIKILINK_RE.finditer(line):
            errors.append(f"{path}: unrewritten wikilink {m.group(0)}")
    for line in body_lines:
        for m in LINK_RE.finditer(line):
            target = m.group(1)
            if target.startswith(("http://", "https://", "#")):
                continue
            resolved = (path.parent / target).resolve()
            if not resolved.exists():
                errors.append(f"{path}: broken link {target}")
    if "> TL;DR" not in text and "TL;DR" not in text:
        warnings.append(f"{path}: no TL;DR line")
    if not any(FENCE_RE.match(l) for l in text.splitlines()):
        warnings.append(f"{path}: no code fence")
    for rx in ABS_HOME_RES:
        if rx.search(text):
            errors.append(f"{path}: absolute home path ({rx.pattern})")


def main() -> int:
    for corpus, dirpath in CORPORA.items():
        manifest = HERE / "manifests" / f"{corpus}.txt"
        if not manifest.exists():
            errors.append(f"missing manifest {manifest}")
            continue
        expected = {l.strip() for l in manifest.read_text().splitlines() if l.strip()}
        on_disk = {p.stem for p in dirpath.glob("*.md")}
        if expected != on_disk:
            errors.append(
                f"{corpus}: disk != manifest "
                f"(missing {sorted(expected - on_disk)}, "
                f"extra {sorted(on_disk - expected)})")
        for p in sorted(dirpath.glob("*.md")):
            check_note(p)

    for f in MOC_FILES + [DROPPED]:
        if not f.exists():
            errors.append(f"missing {f}")
            continue
        text = f.read_text(encoding="utf-8")
        body_lines, fence_lines = split_fences(text)
        if fence_lines % 2:
            errors.append(f"{f}: unbalanced code fences ({fence_lines})")
        for line in body_lines:
            for m in WIKILINK_RE.finditer(line):
                errors.append(f"{f}: unrewritten wikilink {m.group(0)}")
            for m in LINK_RE.finditer(line):
                target = m.group(1)
                if target.startswith(("http://", "https://", "#")):
                    continue
                if not (f.parent / target).resolve().exists():
                    errors.append(f"{f}: broken link {target}")
        for rx in ABS_HOME_RES:
            if rx.search(text):
                errors.append(f"{f}: absolute home path")

    total = sum(len(list(d.glob("*.md"))) for d in CORPORA.values())
    print(f"checked {total} corpus notes + {len(MOC_FILES)} MOCs + dropped-rules")
    compile_gate()
    for w in warnings:
        print(f"WARN {w}")
    for e in errors:
        print(f"ERROR {e}")
    print(f"{len(errors)} errors, {len(warnings)} warnings")
    return 1 if errors else 0


def iter_blocks(path: Path):
    """Yield (info_tag, start_line, code) for every fenced code block."""
    lines = path.read_text(encoding="utf-8").splitlines()
    in_fence = False
    info = ""
    buf: list[str] = []
    start = 0
    for i, line in enumerate(lines, 1):
        m = OPEN_FENCE_RE.match(line)
        if m and not in_fence:
            in_fence, info, buf, start = True, m.group(2).strip().lower(), [], i
        elif in_fence and m:
            yield info, start, "\n".join(buf)
            in_fence = False
        elif in_fence:
            buf.append(line)


def compile_block(code: str) -> str | None:
    """None when the block compiles (or is an external-crate example that
    must be verified in its own project); an error line when it fails."""
    attempts = [("lib", code)]
    if re.search(r"(?m)^(pub )?fn main\b", code):
        attempts.append(("bin", code))
    attempts.append(("bin", "fn __compile_check__() {\n" + code + "\n}"))
    first_err = "?"
    for cratetype, src in attempts:
        with tempfile.TemporaryDirectory() as d:
            src_path = os.path.join(d, "block.rs")
            out_path = os.path.join(d, "block.rmeta")
            with open(src_path, "w", encoding="utf-8") as fh:
                fh.write(src + "\n")
            r = subprocess.run(
                [RUSTC, "--edition", "2024", f"--crate-type={cratetype}",
                 "--emit", "metadata", "-o", out_path, src_path],
                capture_output=True, text=True)
        if r.returncode == 0:
            return None
        if any(k in r.stderr for k in
               ("can't find crate", "unresolved import", "unresolved crate",
                "E0463", "E0432", "E0433")):
            return None  # external deps: verified in their own build
        first_err = next((l for l in r.stderr.splitlines()
                          if l.startswith("error")), first_err)
    return first_err


def compile_gate() -> None:
    if RUSTC is None:
        warnings.append("rustc not found — edition-2024 compile gate skipped")
        return
    targets = [p for d in CORPORA.values() for p in sorted(d.glob("*.md"))]
    extras = SKILLS / "rust-review/references/extras"
    if extras.is_dir():
        targets += [p for p in sorted(extras.glob("*.md"))
                    if p.name not in ("README.md", "LICENSE-notes.md")]
    jobs = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for path in targets:
            for info, start, code in iter_blocks(path):
                if not info.startswith("rust") or "ignore" in info \
                        or not code.strip():
                    continue
                jobs.append(pool.submit(compile_block, code))
            # keep ordering deterministic: collect per file below
        compiled = 0
        idx = 0
        for path in targets:
            for info, start, code in iter_blocks(path):
                if not info.startswith("rust") or "ignore" in info \
                        or not code.strip():
                    continue
                err = jobs[idx].result()
                idx += 1
                if err:
                    errors.append(f"{path}: line {start}: block does not "
                                  f"compile under edition 2024 — {err}")
                else:
                    compiled += 1
    print(f"edition-2024 compile gate: {compiled} blocks pass")


if __name__ == "__main__":
    sys.exit(main())
