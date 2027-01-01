#!/usr/bin/env python3
"""Vendor the three verified Rust corpora from the pkm vault into these skills.

Sources (read-only): the pkm vault, default ~/Projects/pkm —
  - rust-idioms: 161 atomic compile-verified rule notes   -> rust-review
  - rust-design-patterns: 36 pattern notes                -> rust-patterns
  - rust-software-architecture: 14 architecture notes     -> rust-architecture

Membership is derived from the vault ledgers and the rust-idioms skill file,
cross-checked against note files on disk, and pinned to the expected counts —
a silently changed corpus fails instead of half-vendoring.

Transformations: vault frontmatter is replaced by a provenance comment;
[[wikilinks]] are rewritten to relative paths inside the skills tree (plain
text when the target is not vendored); vendor_cleanup.py then strips references
to vault-only personal notes and project artifacts; each note keeps its code
fences and `## Sources` citations verbatim.

Usage:
    vendor_corpus.py [--vault PATH] [--manifests-out DIR]

Maintenance script for the repo owner — agents consuming the skills never run
it. Re-run after vault updates, then check_corpus.py, then commit.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

from vendor_cleanup import postprocess

SKILLS = Path(__file__).resolve().parents[2]  # .../rust-taste/scripts -> skills root
DEFAULT_VAULT = Path.home() / "Projects" / "pkm"

# corpus key -> output layout, relative to the repo root
CORPORA = {
    "idioms": {
        "dir": "rust-review/references/idioms",
        "moc_slug": "rust-idioms-moc",
        "expected": 161,
    },
    "patterns": {
        "dir": "rust-patterns/references/patterns",
        "moc_slug": "rust-design-patterns-moc",
        "expected": 36,
    },
    "architecture": {
        "dir": "rust-architecture/references/architecture",
        "moc_slug": "software-architecture-moc",
        "expected": 14,
    },
}

LEDGERS = {
    "idioms": "projects/rust-idioms/rust-idioms-ledger.md",
    "patterns": "projects/rust-design-patterns/rust-design-patterns-ledger.md",
    "architecture": "projects/rust-software-architecture/rust-software-architecture-ledger.md",
}
IDIOM_SKILL = ".agents/skills/rust-idioms/SKILL.md"
EXPECTED_CUT = 73

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
WIKILINK_RE = re.compile(r"\[\[([^\]|\s]+)(?:#[^\]|]*)?(?:\|([^\]]+))?\]\]")
FENCE_RE = re.compile(r"^\s*(```|~~~)")


def table_rows(text: str):
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("|") and s.endswith("|") and len(s) > 2:
            yield [c.strip() for c in s[1:-1].split("|")]


def ledger_committed(vault: Path, corpus: str) -> set[str]:
    """Slugs from ledger rows: first cell is a slug, last cell is `committed`."""
    notes = vault / "notes"
    out = set()
    text = (vault / LEDGERS[corpus]).read_text(encoding="utf-8")
    for cells in table_rows(text):
        if (len(cells) >= 3 and cells[-1] == "committed"
                and cells[0] != cells[-1] and SLUG_RE.match(cells[0])
                and (notes / f"{cells[0]}.md").exists()):
            out.add(cells[0])
    return out


def ledger_cut(vault: Path) -> list[tuple[str, str]]:
    """Cut rows (concept, reason): `concept | source | reason | cut`.
    Pinned to EXPECTED_CUT; malformed cut rows (a `|` inside a reason
    changes the column count) fail instead of being silently skipped."""
    text = (vault / LEDGERS["idioms"]).read_text(encoding="utf-8")
    rows = []
    malformed = []
    for cells in table_rows(text):
        if cells[-1] != "cut" or cells[0] == "cut":
            continue
        if len(cells) == 4 and SLUG_RE.match(cells[0]):
            rows.append((cells[0], cells[2].strip(" .*")))
        else:
            malformed.append(" | ".join(cells)[:120])
    if malformed:
        sys.exit(f"unparsed cut rows in {LEDGERS['idioms']}:\n  "
                 + "\n  ".join(malformed))
    if len(rows) != EXPECTED_CUT:
        sys.exit(f"cut rows: expected {EXPECTED_CUT}, ledger yields "
                 f"{len(rows)}")
    return rows


def extract_idioms(vault: Path) -> list[str]:
    """The 161 slugs listed in the vault's rust-idioms skill, cross-checked."""
    notes = vault / "notes"
    moc_slugs = {c["moc_slug"] for c in CORPORA.values()}
    text = (vault / IDIOM_SKILL).read_text(encoding="utf-8")
    listed = {
        t for t in re.findall(r"`([^`\s]+)`", text)
        if SLUG_RE.match(t) and t not in moc_slugs
        and (notes / f"{t}.md").exists()
    }
    ledger = ledger_committed(vault, "idioms")
    if listed != ledger:
        only_skill = sorted(listed - ledger)
        only_ledger = sorted(ledger - listed)
        sys.exit(f"idioms membership mismatch\n  skill-only: {only_skill}\n"
                 f"  ledger-only: {only_ledger}")
    return sorted(listed)


def extract(vault: Path) -> dict[str, list[str]]:
    membership = {"idioms": extract_idioms(vault)}
    for corpus in ("patterns", "architecture"):
        slugs = ledger_committed(vault, corpus)
        slugs.discard(CORPORA[corpus]["moc_slug"])
        membership[corpus] = sorted(slugs)

    # disjointness + counts
    seen: dict[str, str] = {}
    for corpus, slugs in membership.items():
        expected = CORPORA[corpus]["expected"]
        if len(slugs) != expected:
            sys.exit(f"{corpus}: expected {expected} notes, ledger yields "
                     f"{len(slugs)}")
        for s in slugs:
            if s in seen:
                sys.exit(f"slug {s} in both {seen[s]} and {corpus}")
            seen[s] = corpus
    return membership


def strip_frontmatter(text: str) -> str:
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        if end != -1:
            rest = text[end + 4:]
            return rest.lstrip("\n")
    return text


def rewrite_wikilinks(text: str, out_path: Path, slug_to_dir: dict[str, Path],
                      moc_outputs: dict[str, Path]) -> str:
    """Rewrite [[target|alias]] outside code fences. Falls back to plain text
    when the target is not part of the vendored tree."""

    def repl(m: re.Match) -> str:
        target, alias = m.group(1), m.group(2)
        dest = slug_to_dir.get(target) or moc_outputs.get(target)
        label = alias or target
        if dest is None:
            return f"`{label}`"  # vault-internal ref: keep as plain text
        rel = os.path.relpath(dest, out_path.parent)
        return f"[{label}]({rel})"

    lines = text.splitlines(keepends=True)
    in_fence = False
    out = []
    for line in lines:
        if FENCE_RE.match(line):
            in_fence = not in_fence
            out.append(line)
            continue
        out.append(line if in_fence else WIKILINK_RE.sub(repl, line))
    return "".join(out)


def vault_stamp(vault: Path) -> str:
    """sha @ <vault HEAD commit date> — deterministic: re-running on a later
    day with an unchanged vault must not churn every provenance header."""
    try:
        sha = subprocess.run(["git", "-C", str(vault), "rev-parse", "--short",
                              "HEAD"], capture_output=True, text=True,
                             check=True).stdout.strip()
        date = subprocess.run(
            ["git", "-C", str(vault), "log", "-1", "--format=%cd",
             "--date=short", "HEAD"],
            capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return "unknown"
    return f"{sha} @ {date}"


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Vendor the pkm Rust corpora into the rust-* skills")
    ap.add_argument("--vault", type=Path, default=DEFAULT_VAULT)
    ap.add_argument("--manifests-out", type=Path,
                    default=Path(__file__).resolve().parent / "manifests")
    args = ap.parse_args()
    vault = args.vault.expanduser().resolve()
    if not (vault / "notes").is_dir():
        sys.exit(f"vault not found: {vault}")

    membership = extract(vault)
    stamp = vault_stamp(vault)
    slug_to_corpus = {s: c for c, ss in membership.items() for s in ss}

    def corpus_dir(corpus: str) -> Path:
        return SKILLS / CORPORA[corpus]["dir"]

    slug_to_dir = {s: corpus_dir(c) / f"{s}.md" for s, c in slug_to_corpus.items()}
    moc_outputs = {
        c["moc_slug"]: corpus_dir(k).parent / f"{k}-moc.md"
        for k, c in CORPORA.items()
    }
    all_outputs = {**slug_to_dir, **moc_outputs}

    written = 0
    for slug, out_path in sorted(all_outputs.items()):
        src = vault / "notes" / f"{slug}.md"
        text = src.read_text(encoding="utf-8")
        body = strip_frontmatter(text)
        body = rewrite_wikilinks(body, out_path, slug_to_dir, moc_outputs)
        body = postprocess(body, slug)
        header = (
            f"<!-- Vendored from the pkm vault: notes/{slug}.md "
            f"(vault {stamp}). Regenerate with\n"
            f"     dot_agents/skills/rust-taste/scripts/vendor_corpus.py — edit the vault "
            f"note, never this copy. -->\n\n"
        )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(header + body, encoding="utf-8")
        written += 1

    # dropped-rules record: the 73 cut rows of the idioms ledger
    cuts = ledger_cut(vault)
    dropped = corpus_dir("idioms").parent / "dropped-rules.md"
    lines = [
        f"<!-- Vendored from the pkm vault: {LEDGERS['idioms']} cut rows "
        f"(vault {stamp}). -->\n",
        "# Idiom rules that were seen and deliberately dropped\n",
        f"The rust-idioms Wave A scan considered these {len(cuts)} concepts and cut them\n",
        "with the recorded reason. Cite a line here to close a review debate: the\n",
        "rule is not missing, it was rejected — treat it as settled unless new evidence\n",
        "is written up. Rows marked **reopened** have a replacement note in `extras/`.\n",
    ]
    for c, r in cuts:
        if c == "doc-section-headings-panics-errors":
            r += (" — **reopened** by `extras/rustdoc-error-panic-safety-sections.md`: "
                  "`missing_errors_doc`/`missing_panics_doc` made the headings toolchain-checkable.")
        lines.append(f"- **{c}** — {r}\n")
    dropped.write_text("".join(lines), encoding="utf-8")

    # manifests for audit
    args.manifests_out.mkdir(parents=True, exist_ok=True)
    for corpus, slugs in membership.items():
        (args.manifests_out / f"{corpus}.txt").write_text(
            "".join(f"{s}\n" for s in slugs), encoding="utf-8")
    try:
        vault_display = "~" / vault.relative_to(Path.home())
    except ValueError:
        vault_display = "<external vault>"
    (args.manifests_out / "GENERATED.txt").write_text(
        f"vault: {vault_display}\nvault stamp: {stamp}\n"
        f"idioms={len(membership['idioms'])} patterns="
        f"{len(membership['patterns'])} architecture="
        f"{len(membership['architecture'])} cut_rows={len(cuts)}\n",
        encoding="utf-8")

    print(f"vendored {written} notes + dropped-rules.md "
          f"({len(cuts)} cut rows) from {vault} ({stamp})")
    for corpus, slugs in membership.items():
        print(f"  {corpus}: {len(slugs)} -> {CORPORA[corpus]['dir']}")


if __name__ == "__main__":
    main()
