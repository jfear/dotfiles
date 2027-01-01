"""Curated cleanup applied to the vendored consumer copy.

The raw vault notes know about the owner's private project notes, ledgers,
recipes, and wave history. Those references are not vendored and would be
dead pointers in a self-contained skill, so this deterministic post-process
strips them after wikilink rewriting (and fails loudly if a vault update
changes a passage this table expects).

Maintenance-only; never imported by consuming agents.
"""

from __future__ import annotations

import re

# Names that must not survive into the installed copy: they are vault-only
# personal notes or project artifacts, not files under references/.
FORBIDDEN_REFS = (
    "session-core-rust-architecture",
    "rust-gui-framework-tradeoffs",
    "rust-software-architecture",
    "rust-software-architecture-ledger",
    "rust-software-architecture-recipe",
    "rust-idioms-ledger",
    "rust-idioms-recipe",
    "rust-design-patterns",
    "rust-design-patterns-ledger",
    "rust-design-patterns-recipe",
    "daemon-attach-or-start-handshake",
    "per-connection-queue-backpressure",
    "snapshot-attach-not-event-replay",
)

# Edition-2024 syntax repairs for the vendored code blocks (upstream fix
# belongs in the vault notes — tracked in https://github.com/jfear/pkm/issues/1;
# delete an entry once the vault catches up — postprocess() fails loudly
# when an expected passage is gone). The suite
# mandates `edition = "2024"` (rust-crates), so every vendored block must
# compile under it: bare `#[no_mangle]` and bare `extern` blocks became
# hard errors, `unsafe fn` bodies are no longer implicit unsafe contexts,
# and `env::{set_var,remove_var}` became unsafe.
POSTPROCESS: dict[str, list[tuple[str, str]]] = {
    "contain-unsafe-in-minimal-module": [
        ('        // contract, which the caller has guaranteed to us.\n'
         '        strlen(ptr)\n',
         '        // contract, which the caller has guaranteed to us.\n'
         '        unsafe { strlen(ptr) }\n'),
        ('// No containment: the raw operations sit in a free-floating `unsafe fn`\n'
         '// whose whole body is an unsafe context, so every caller inherits the\n'
         '// invariants and the audit surface is the entire function.',
         '// No containment: the raw operations sit in a free-floating `unsafe fn`\n'
         '// whose contract nothing checks at the boundary, so every caller\n'
         '// inherits the invariants and the audit surface is the whole body.'),
        ('    let len = strlen(word);\n'
         '    let text = CStr::from_ptr(word).to_string_lossy().to_uppercase();',
         '    let len = unsafe { strlen(word) };\n'
         '    let text = unsafe { CStr::from_ptr(word) }.to_string_lossy().to_uppercase();'),
    ],
    "convert-foreign-errors-early": [
        ('fn main() {\n    env::set_var("PORT", "80x0");\n    let err = read_port()',
         'fn main() {\n    // SAFETY: single-threaded example; nothing else reads the env.\n'
         '    unsafe { env::set_var("PORT", "80x0") };\n    let err = read_port()'),
        ('    env::remove_var("PORT");\n    let missing = read_port()',
         '    // SAFETY: single-threaded example; nothing else reads the env.\n'
         '    unsafe { env::remove_var("PORT") };\n    let missing = read_port()'),
        ('    env::set_var("PORT", "80x0");\n    let unparseable = read_port()',
         '    unsafe { env::set_var("PORT", "80x0") };\n    let unparseable = read_port()'),
    ],
    "lazy-init-globals-with-once-lock": [
        ('static mut LOG: Vec<String> = Vec::new();\n',
         '// Since edition 2024 even this needs a waiver: `static_mut_refs` is\n'
         '// deny-by-error, the idiom no longer compiles un-annotated.\n'
         '#![allow(static_mut_refs)]\n'
         'static mut LOG: Vec<String> = Vec::new();\n'),
    ],
    "actor-single-writer-in-rust": [
        ('by message send.[^1] Erlang industrialized the practical subset. "Single writer"\n'
         'is the engineering phrasing the vault uses for the same invariant: exactly one\n'
         'execution context mutates each piece of state, everyone else queues behind its\n'
         'mailbox — the principle the `session-core-rust-architecture` design is built\n'
         'on ("the core never waits on a client and never waits on a child").',
         'by message send.[^1] Erlang industrialized the practical subset. "Single writer"\n'
         'is the engineering phrasing for the same invariant: exactly one\n'
         'execution context mutates each piece of state, everyone else queues behind its\n'
         'mailbox — the principle a single-writer session core is built\n'
         'on ("the core never waits on a client and never waits on a child").'),
        ('- Cross-corpus: the `session-core-rust-architecture` is this design at process\n'
         '  scale — one core task owns all session state, clients are equal peers whose',
         '- At process scale this design is a session core: one core task owns all\n'
         '  session state, clients are equal peers whose'),
        ('- `session-core-rust-architecture` — the settled worked instance: commands in,\n'
         '  revisioned state out\n', ''),
        ('- `per-connection-queue-backpressure` — the writer-side rule that keeps a\n'
         '  single writer from stalling on slow readers\n', ''),
        ('    beside `unbounded` documented "**without** backpressure"[^3] — the\n'
         '    `per-connection-queue-backpressure` decision, spelled out at the\n'
         '    constructor level.',
         '    beside `unbounded` documented "**without** backpressure"[^3] — the\n'
         '    per-connection queue backpressure decision, spelled out at the\n'
         '    constructor level.'),
    ],
    "core-plus-thin-clients-in-rust": [
        ('The vault already settled the internal design of the hard instance of this\n'
         'topology — a session core serving GUI/CLI/agent clients as equal peers: **single\n'
         'writer, commands in / revisioned state out, the core never waits on a client** —\n'
         'see `session-core-rust-architecture`. This note applies that result and maps\n'
         'where the shape shows up; it does not re-litigate it.',
         'For the hard instance of this topology — a session core serving GUI/CLI/agent\n'
         'clients as equal peers — the default internal design is **single writer,\n'
         'commands in / revisioned state out, the core never waits on a client**. This\n'
         'note maps where the shape shows up; it does not re-litigate it.'),
        ('  pay: transport, framing, versioning, reconnection/attach semantics\n'
         '  (`daemon-attach-or-start-handshake`), and pushed-event wakeups for UIs\n'
         '  (`rust-gui-framework-tradeoffs`).',
         '  pay: transport, framing, versioning, reconnection/attach semantics, and\n'
         '  pushed-event wakeups for UIs.'),
        ('  ([pipes-and-filters-in-rust](pipes-and-filters-in-rust.md)); the client face for GUIs meets TEA\n'
         '  ([elm-architecture-in-rust](elm-architecture-in-rust.md)) and the framework choice\n'
         '  (`rust-gui-framework-tradeoffs`).',
         '  ([pipes-and-filters-in-rust](pipes-and-filters-in-rust.md)); the client face for GUIs meets TEA\n'
         '  ([elm-architecture-in-rust](elm-architecture-in-rust.md)).'),
        ('- `session-core-rust-architecture` — the settled internal design this topology\n'
         '  wraps (single writer, commands in / revisioned state out)\n'
         '- `daemon-attach-or-start-handshake` — the price ticket of the protocol grade\n'
         '- `rust-gui-framework-tradeoffs` — how pushed events wake a client UI\n', ''),
        ('  policy, and an event-delivery wake-up problem before your first feature\n'
         '  (`daemon-attach-or-start-handshake`).',
         '  policy, and an event-delivery wake-up problem before your first feature\n'
         '  (an attach-or-start handshake).'),
    ],
    "elm-architecture-in-rust": [
        ('rendering decision is pushed out of the state machine entirely\n'
         '(`rust-gui-framework-tradeoffs`: TEA is the state discipline; the framework\n'
         'matrix is the render plane).',
         'rendering decision is pushed out of the state machine entirely: TEA is the\n'
         'state discipline, and the framework matrix is the render plane.'),
        ('  is the wrong cost model — that is a render-plane problem\n'
         '  (`rust-gui-framework-tradeoffs` audits egui/iced/Slint on exactly this axis,\n'
         '  and ranks egui first for data-visualization clients).',
         '  is the wrong cost model — that is a render-plane problem; choose the GUI\n'
         '  framework for rendering throughput, not for its state model.'),
        ('  one value" quietly re-states where truth lives in the wrong process\n'
         '  (`session-core-rust-architecture`, [core-plus-thin-clients-in-rust](core-plus-thin-clients-in-rust.md)).',
         '  one value" quietly re-states where truth lives in the wrong process\n'
         '  ([core-plus-thin-clients-in-rust](core-plus-thin-clients-in-rust.md)).'),
        ('- `rust-gui-framework-tradeoffs` — TEA is the state discipline; that note is\n'
         '  the render-plane decision\n', ''),
    ],
    "event-sourcing-cqrs-in-rust": [
        ("  product; buy the log only when someone will query it. (This corpus's own\n"
         '  session-core design made the opposite trade deliberately: ephemeral events,\n'
         '  coherence by re-snapshot — `snapshot-attach-not-event-replay`, applied not\n'
         '  re-litigated in `session-core-rust-architecture`.)',
         '  product; buy the log only when someone will query it. (A single-writer\n'
         '  session core can make the opposite trade deliberately: ephemeral events,\n'
         '  coherence by re-snapshot when snapshots, not logs, carry truth.)'),
        ('- applies-to **session-core**: the settled design is CQRS-shaped on the\n'
         '  command/query axis (commands in, revisioned state out) and pointedly *not*\n'
         '  event-sourced — applying the settled verdict, not re-litigating it\n'
         '  (`session-core-rust-architecture`).',
         '- applies-to **command/query daemons**: a command-in / revisioned-state-out\n'
         '  design is CQRS-shaped on the command/query axis and pointedly *not*\n'
         '  event-sourced when audit/replay is not required.'),
        ('- `session-core-rust-architecture` — the settled sibling that chose ephemeral\n'
         '  events on purpose\n'
         '- `snapshot-attach-not-event-replay` — epoch + revision: the coherence\n'
         "  protocol when you *don't* keep the log\n", ''),
        ('state worth an audit log. A balance ledger exercises every invariant in one\n'
         'screen, including the snapshot rule the session-core research settled for\n'
         'clients (`snapshot-attach-not-event-replay`).',
         'state worth an audit log. A balance ledger exercises every invariant in one\n'
         'screen, including the snapshot rule for clients: attach to a revisioned\n'
         'snapshot and re-snapshot on a gap, never replay the whole log.'),
        ('- with **snapshot-attach-not-event-replay**: the client-coherence protocol for\n'
         '  exactly this design\'s outputs — revisions on state-bearing messages,\n'
         '  re-snapshot on gap, and the honesty rule that a core must refuse replay it',
         '- with **snapshot-plus-revision attachment**: the client-coherence protocol for\n'
         '  exactly this design\'s outputs — revisions on state-bearing messages,\n'
         '  re-snapshot on gap, and the honesty rule that a core must refuse replay it'),
    ],
    "pipes-and-filters-in-rust": [
        ('which message classes drop — `per-connection-queue-backpressure`).',
         'which message classes drop — the per-connection queue backpressure decision).'),
        ('- `per-connection-queue-backpressure` — when the pipe is a per-client queue,\n'
         '  the drop policy is the decision\n', ''),
    ],
    "sans-io-in-rust": [
        ('- applies-to **session-core**: a command-in / revisioned-state-out core is\n'
         '  driven exactly this way — the settled design applies, not re-litigated\n'
         '  (`session-core-rust-architecture`).\n', ''),
        ('- `session-core-rust-architecture` — a driven core as settled product design\n', ''),
    ],
    "software-architecture-moc": [
        ('> TL;DR: the front door to the architecture reference corpus built by the\n'
         '> `rust-software-architecture` project — one note per design: its origin, its\n'
         '> dependency rule, the smallest compile-verified Rust shape, real-repo file\n'
         '> cites at recorded commits, and an honest verdict including "the brand adds\n'
         '> nothing" where true. Start at the consult table below — it is the finalized\n'
         '> front door: every tool shape in scope has exactly one starting row. All\n'
         '> fourteen notes landed 2026-12-31 across five waves and the project closed the\n'
         '> same day (forward links all resolve; the sibling corpora [rust-idioms-moc](../../rust-review/references/idioms-moc.md)\n'
         '> and [rust-design-patterns-moc](../../rust-patterns/references/patterns-moc.md) link here) — contract and full history in\n'
         '> `rust-software-architecture-ledger` and\n'
         '> `rust-software-architecture-recipe`.',
         '> TL;DR: the front door to the Rust architecture reference corpus — one note\n'
         '> per design: its origin, its dependency rule, the smallest compile-verified\n'
         '> Rust shape, real-repo file cites at recorded commits, and an honest verdict\n'
         '> including "the brand adds nothing" where true. Start at the consult table\n'
         '> below: every tool shape in scope has exactly one starting row. Sibling\n'
         '> corpora [rust-idioms-moc](../../rust-review/references/idioms-moc.md) and\n'
         '> [rust-design-patterns-moc](../../rust-patterns/references/patterns-moc.md)\n'
         '> link here.'),
        ('  | Shared mutable state, concurrent clients         | [actor-single-writer-in-rust](architecture/actor-single-writer-in-rust.md)'
         '                                              | one owner task, messages in — the mechanism inside a session core'
         ' (`session-core-rust-architecture`)     |',
         '  | Shared mutable state, concurrent clients         | [actor-single-writer-in-rust](architecture/actor-single-writer-in-rust.md)'
         '                                              | one owner task, messages in — the mechanism inside a session core'
         '                                        |'),
        ('  | GUI app in Rust                                  | [elm-architecture-in-rust](architecture/elm-architecture-in-rust.md)'
         ' + `rust-gui-framework-tradeoffs`              | TEA is the state discipline; the framework note is the rendering decision'
         '                                  |',
         '  | GUI app in Rust                                  | [elm-architecture-in-rust](architecture/elm-architecture-in-rust.md)'
         '                                              | TEA is the state discipline; choose the GUI framework separately for its render plane'
         '                      |'),
        ('## Related\n\n'
         '- `rust-software-architecture` — the project this corpus answers\n'
         '- `rust-software-architecture-recipe` — schema, firewall, verification\n'
         '  contract every note follows\n'
         '- `rust-software-architecture-ledger` — sources, commits, row statuses\n'
         '- [rust-idioms-moc](../../rust-review/references/idioms-moc.md) — the write-time rules layer these notes assume\n'
         '- [rust-design-patterns-moc](../../rust-patterns/references/patterns-moc.md) — object-level patterns, deliberately out of\n'
         '  scope here\n'
         '- `session-core-rust-architecture` — the settled worked instance of the\n'
         '  core+clients topology\n\n'
         '## References\n\n'
         'Project provenance (frozen problem statement, wave-0 audit):\n'
         "`rust-software-architecture` §References. Per-note citations live in each\n"
         "note's own `## References`.",
         '## Related\n\n'
         '- [rust-idioms-moc](../../rust-review/references/idioms-moc.md) — the write-time rules layer these notes assume\n'
         '- [rust-design-patterns-moc](../../rust-patterns/references/patterns-moc.md) — object-level patterns, deliberately out of\n'
         '  scope here\n\n'
         '## References\n\n'
         "Per-note citations live in each note's own `## References`."),
        ('## Wave 1 — written (2026-12-31)', '## Core shapes'),
        ('## Wave 2 — dataflow and state (written 2026-12-31)', '## Dataflow and state'),
        ('## Wave 3 — the dependency-rule family (written 2026-12-31)', '## The dependency-rule family'),
        ('## Wave 4 — grouping and protocols (written 2026-12-31)', '## Grouping and protocols'),
        ('## Wave 5 — extension and history (written 2026-12-31)', '## Extension and history'),
    ],
    "rust-design-patterns-moc": [
        ('> TL;DR: detailed human-readable reference notes built by the\n'
         '> `rust-design-patterns` project — 23 Gang of Four (GoF) patterns (their OOP\n'
         '> origin: intent, motivation, ASCII structure, consequences) and 13 Rust-native\n'
         '> techniques, each with its Rust rendering and a cited verdict. All seven\n'
         '> writing waves are complete (closed 2026-12-31); the frozen record of every\n'
         '> row: `rust-design-patterns-ledger`.\n\n'
         'Every note follows `rust-design-patterns-recipe`:',
         '> TL;DR: detailed human-readable reference notes — 23 Gang of Four (GoF)\n'
         '> patterns (their OOP origin: intent, motivation, ASCII structure,\n'
         '> consequences) and 13 Rust-native techniques, each with its Rust rendering and\n'
         '> a cited verdict.\n\n'
         'Every note follows the corpus schema:'),
        ('## Creational (wave 1 — written)', '## Creational'),
        ('## Structural (wave 2 — written)', '## Structural'),
        ('## Behavioral (wave 3 — written)', '## Behavioral'),
        ('## Rust-native: type system (wave 5 — written)', '## Rust-native: type system'),
        ('## Rust-native: runtime & state (wave 6 — written)', '## Rust-native: runtime & state'),
        ('## Rust-native: composition & modules (wave 7 — written)', '## Rust-native: composition & modules'),
        ('- `rust-design-patterns` — the project these notes serve\n'
         '- `rust-design-patterns-ledger` — the backlog; status of every row\n'
         "- `rust-design-patterns-recipe` — the contract each note's shape follows\n", ''),
    ],
    "facade-in-rust": [
        ("    chapter's \"modules and crates as facades\" section (chapter number from the\n"
         "    edition's table of contents, recorded in `rust-design-patterns-ledger`).",
         "    chapter's \"modules and crates as facades\" section (chapter number from the\n"
         "    edition's table of contents)."),
    ],
    "rust-idioms-moc": [
        ('> TL;DR: atomic, compile-verified Rust idiom notes built by the `rust-idioms`\n'
         '> project; one link per written note, grouped by the decision you are making,\n'
         '> not by the wave that produced it.\n\n'
         'Every note here follows `rust-idioms-recipe`: an imperative rule, a\n'
         '`Use when / avoid when` payload, and a good/bad example pair verified against a\n'
         'stable toolchain. All five writing waves are complete: every kept row of\n'
         '`rust-idioms-ledger` is a note here (the 73 cut rows stay recorded there with\n'
         'their reasons).',
         '> TL;DR: atomic, compile-verified Rust idiom notes; one link per written note,\n'
         '> grouped by the decision you are making.\n\n'
         'Every note has an imperative rule, a `Use when / avoid when` payload, and a\n'
         'good/bad example pair verified against a stable toolchain. The 73 cut\n'
         'concepts are recorded in [dropped-rules.md](dropped-rules.md).'),
        ('- `rust-idioms` — the project these notes serve\n'
         '- `rust-idioms-ledger` — the backlog; status of every row, kept or cut\n'
         "- `rust-idioms-recipe` — the contract each note's shape and verification\n"
         '  follow\n', ''),
    ],
}


FENCE_RE = re.compile(r"^\s*(```|~~~)")
NO_MANGLE_RE = re.compile(r"^(\s*)#\[no_mangle\]\s*$")
EXTERN_OPEN_RE = re.compile(r'^(\s*)(pub )?extern "[A-Za-z0-9_-]+" \{$')
EXTERN_CLOSE_RE = re.compile(r"^\s*\}\s*$")
EXTERN_FN_RE = re.compile(r"^(\s*)(pub )?fn (?!unsafe |safe )")
EXTERN_STATIC_RE = re.compile(r"^(\s*)(pub )?static (?!unsafe )")


def fix_edition_2024(text: str) -> str:
    """Rewrite edition-2021-only FFI spellings to their edition-2024 form
    (inside code fences only): `#[unsafe(no_mangle)]`, `unsafe extern "C"`
    blocks with every declared item explicitly marked `unsafe`."""
    out: list[str] = []
    in_fence = False
    extern_indent: str | None = None
    for line in text.splitlines(keepends=True):
        if FENCE_RE.match(line):
            in_fence = not in_fence
            extern_indent = None
            out.append(line)
            continue
        if not in_fence:
            out.append(line)
            continue
        bare = line.rstrip("\n")
        if extern_indent is not None:
            if EXTERN_CLOSE_RE.match(bare) and bare.startswith(extern_indent):
                extern_indent = None
            else:
                line = EXTERN_FN_RE.sub(r"\1\2unsafe fn ", line)
                line = EXTERN_STATIC_RE.sub(r"\1\2unsafe static ", line)
        elif EXTERN_OPEN_RE.match(bare):
            extern_indent = EXTERN_OPEN_RE.match(bare).group(1)
            line = line.replace("extern ", "unsafe extern ", 1)
        elif NO_MANGLE_RE.match(bare):
            line = NO_MANGLE_RE.sub(r"\1#[unsafe(no_mangle)]", line)
        out.append(line)
    return "".join(out)


def postprocess(text: str, slug: str) -> str:
    """Apply the curated consumer-copy cleanup for one vendored slug."""
    for old, new in POSTPROCESS.get(slug, []):
        if old not in text:
            raise SystemExit(
                f"vendor_cleanup: expected passage missing in {slug}: "
                f"{old[:80]!r}")
        text = text.replace(old, new, 1)
    text = fix_edition_2024(text)
    for ref in FORBIDDEN_REFS:
        if re.search(rf"(?<![a-z0-9-]){re.escape(ref)}(?![a-z0-9-])", text):
            raise SystemExit(
                f"vendor_cleanup: vault-only reference {ref!r} survived in {slug}")
    return text
