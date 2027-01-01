<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/fcis-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Functional core, imperative shell — the idea is one sentence, keeping it is the whole problem, and in Rust only a crate boundary can do the keeping

> TL;DR: split pure decisions from impure doing and the majority of behavior
> becomes mock-free testable; Rust does not enforce purity anywhere a `mod`
> boundary is involved (std is always in scope), so the design only holds when
> the core is a dependency-free, `no_std` crate and everything else is the
> shell.

## The design (origin)

Gary Bernhardt named it in the *Boundaries* talk (SCNA 2012, Destroy All
Software): applications are code that **decides** (the functional core — no I/O,
no clock, no randomness, output determined by input) surrounded by code that
**does** (the imperative shell — reads files, queries databases, prints the
verdict).[^1] The promise is testability economics: everything in the core is
tested by calling a function with data, no mocks, no fixtures, milliseconds per
case; the shell is thin enough to test with a handful of integration checks.

```text
   +-------------------------------------------+
   |              imperative shell             |
   |   read file    call now()    print result |
   |        |                ^          ^      |
   |        v                |          |      |
   |   +---------------------+----------+----+ |
   |   |        functional core         |      |
   |   |  (data in, decision out, pure) |      |
   |   +--------------------------------+      |
   +-------------------------------------------+
```

The boundary is not a layer *over* business logic — it is a cut *through* it:
each feature has a pure deciding part and a thin doing part.

## The dependency rule

The core may call nothing outside itself. One paragraph, and here is the part
that matters in Rust: **the rule is unenforceable inside a crate.** `std::fs`,
`std::net`, `std::time` are in scope in every module of every crate, and there
is no attribute that says "this module may not call them" — purity is not in
Rust's type system. So the rule has exactly two grades:

- *Honorary*: "keep the pure functions pure", typically by naming or a `logic`
  module. Works until a helper quietly calls `Utc::now()`; nothing fails.
- *Enforced*: the core is its own crate whose `Cargo.toml` declares **zero
  runtime dependencies** (test-only dev-dependencies tolerated — the gate
  distinguishes them), carries `#![no_std]` and `#![forbid(unsafe_code)]` (std
  is not a dependency, so empty deps alone don't stop it; `no_std` removes it,
  and the `unsafe` ban closes the door back), plus a CI gate checking nobody
  re-links std by hand.[^2]

The enforced grade is the design. Anything else is the honorary grade with a
diagram in the README.

## The Rust Shape

No framework, no container: the core is plain functions (or `&self` methods on
owned state) taking and returning data; the shell is `main` and the adapters
around it. The running example — filter FASTQ records by quality, print a QC
summary:

```rust,warn
// Core: pure decisions over plain data. A real project puts these in the
// dependency-free crate; here they are just the items above main.
#[derive(Debug, PartialEq)]
enum Verdict { Keep, LowQuality, TooShort }

fn classify(mean_quality: f64, len: usize, min_q: f64, min_len: usize) -> Verdict {
    if len < min_len {
        Verdict::TooShort
    } else if mean_quality < min_q {
        Verdict::LowQuality
    } else {
        Verdict::Keep
    }
}

#[derive(Debug, Default, PartialEq)]
struct Qc {
    kept: usize,
    dropped_low_quality: usize,
    dropped_short: usize,
}

fn tally(verdicts: impl Iterator<Item = Verdict>) -> Qc {
    verdicts.fold(Qc::default(), |mut qc, verdict| {
        match verdict {
            Verdict::Keep => qc.kept += 1,
            Verdict::LowQuality => qc.dropped_low_quality += 1,
            Verdict::TooShort => qc.dropped_short += 1,
        }
        qc
    })
}

// Shell: touch the world, hand data to the core, print what it decided.
fn main() {
    // Standing in for FASTQ quality strings read from stdin: Phred+33, each
    // byte's ASCII value minus 33 is its quality score.
    let qualities = ["IIIII", "!!!!", "!!!!!!", "II"];
    let verdicts = qualities.iter().map(|q| {
        let sum: u32 = q.chars().map(|c| c as u32 - 33).sum();
        classify(sum as f64 / q.len() as f64, q.len(), 20.0, 4)
    });
    let qc = tally(verdicts);
    assert_eq!(qc, Qc { kept: 1, dropped_low_quality: 2, dropped_short: 1 });
    println!("{qc:?}");
}
```

Why Rust takes this shape: functions and enums need no ceremony, `impl Iterator`
keeps the core lazy and pull-based without allocating a stage framework, and the
boundary types are ordinary values — which pairs exactly with
[parse-dont-validate-in-rust](../../../rust-patterns/references/patterns/parse-dont-validate-in-rust.md): the **shell parses** (bytes → typed record),
the **core consumes types that cannot be invalid**, so the core needs no
validation code at all.

When the core must cause something it does not reach out — it **returns the
effect as data** and the shell executes it. Same example, decision-as-value:

```rust,warn
#[derive(Debug, PartialEq)]
enum Effect { Write(String), Summary(usize) }

// The core never opens a file; it says what should happen, as a value.
fn filter(records: &[(&str, f64)], min_q: f64) -> Vec<Effect> {
    records
        .iter()
        .filter(|(_, q)| *q >= min_q)
        .map(|(name, _)| Effect::Write((*name).to_string()))
        .chain(std::iter::once(Effect::Summary(
            records.iter().filter(|(_, q)| *q >= min_q).count(),
        )))
        .collect()
}

fn main() {
    let effects = filter(&[("r1", 35.0), ("r2", 12.0)], 20.0);
    assert_eq!(effects, vec![Effect::Write("r1".into()), Effect::Summary(1)]);
}
```

Once effects-returned-as-data carries your whole app, you have outgrown ad-hoc
FCIS and grown into a framework that generalizes it — Crux's
`update(event) -> Command` loop and Sans-I/O's driver-pull model are the two
Rust destinations (see [core-plus-thin-clients-in-rust](core-plus-thin-clients-in-rust.md) and
[sans-io-in-rust](sans-io-in-rust.md)).

## Where it shows up

- **first-the-filter-then-the-generator** — the enforced grade, end to end:
  - `core/src/lib.rs` at `5fa8b81`: `#![no_std]`, `#![forbid(unsafe_code)]`,
    zero runtime deps (`proptest` as a dev-dependency for its tests, which the
    gate explicitly allows); `fn step(code, event) -> (Code, Vec<Command>)`
    decides a gift card's whole lifecycle, every rejection spelled out (no
    catch-all, so a new state doesn't compile until the match covers it).[^2]
  - `core-gate.sh` and `rejected/*.rs` at `5fa8b81`: CI fails if the core gains
    a dependency, loses an attribute, or re-links std by hand — the `rejected/`
    tree is code that *tries* to touch the world, each file annotated with the
    compiler error that stops it.[^2]
  - `shell/src/lib.rs` at `5fa8b81`: reads state from SQLite, calls `step`,
    writes the decision back — deciding and doing are two calls so tests can
    interleave them.
- **func-core-feature-example** — the honorary grade: `logic.rs` holds
  `check_geofence` and `compare_status` (pure decisions over a location),
  `handler.rs` does the actix/SQLx I/O around them.[^3] Nothing stops `logic.rs`
  from importing `sqlx`; the split is a convention the author maintains, which
  is fine at this size and the honest failure mode at larger ones.
- **funkyrust** (unlicensed — link and describe only) — the design as a numbered
  kata: `solutions/15_functional_core_imperative_shell/` keeps parsing, folding,
  and rendering as pure library functions and confines file reading and printing
  to `main`.[^4]

## When NOT to use it

- **The app *is* the I/O.** A streaming converter whose point is moving bytes
  through transformations gets more machinery than behavior from a decide/do
  split; lazy iterator composition is the lighter idiom
  ([pipeline-composition-in-rust](../../../rust-patterns/references/patterns/pipeline-composition-in-rust.md), [pipes-and-filters-in-rust](pipes-and-filters-in-rust.md)).
- **Small tools.** In a 300-line CLI the shell is most of the program; a
  separate core crate is ceremony around two pure helpers. Keep the pure
  functions; skip the workspace.
- **Value effects cost.** Materializing every effect as `Vec<Command>` allocates
  and defers, and the shell becomes an interpreter for a language the core
  invents — cheap for auditability, expensive when the language is trivial.
  Adopt the value form when you need to *inspect, log, or replay* decisions, not
  by default.
- **Unenforced purity rots.** If you won't gate the crate, the boundary erodes
  toward "most functions are pure", which is where the codebase already was.

## Neighbors

- vs. **hexagonal**: hexagonal lets the domain *name the world* through ports it
  declares (the domain depends on abstractions); FCIS keeps the world out
  entirely (the core depends on nothing). A hexagon center that also practices
  FCIS needs far fewer driven ports — see [hexagonal-in-rust](hexagonal-in-rust.md).
- vs. **sans-io**: same split, opposite control — Sans-I/O libraries expose pure
  state machines that a driver *pulls* on transport events; ad-hoc FCIS core
  *pushes* effect values to its shell. [sans-io-in-rust](sans-io-in-rust.md).
- combines-with **pipes and filters**: each filter is a functional core for its
  stage ([pipeline-composition-in-rust](../../../rust-patterns/references/patterns/pipeline-composition-in-rust.md)).
- vs. **TEA/Elm**: the Elm `update` loop is FCIS turned into an application
  architecture — [elm-architecture-in-rust](elm-architecture-in-rust.md).

## Related

- [parse-dont-validate-in-rust](../../../rust-patterns/references/patterns/parse-dont-validate-in-rust.md) — the boundary types that make the core
  validation-free
- [pipeline-composition-in-rust](../../../rust-patterns/references/patterns/pipeline-composition-in-rust.md) — the lighter idiom when stages are
  iterators, not decided effects
- [sans-io-in-rust](sans-io-in-rust.md) — the pulled, library-grade version of decide/do
- [core-plus-thin-clients-in-rust](core-plus-thin-clients-in-rust.md) — where a command-returning core goes when
  it outgrows its own shell
- [hexagonal-in-rust](hexagonal-in-rust.md) — the family member that opens ports instead of walls

## References

[^1]: Gary Bernhardt, *Boundaries*, SCNA 2012 (Destroy All Software) — the
    naming talk: core/shell split, boundaries at the edges, injecting time and
    I/O. <https://www.destroyallsoftware.com/talks/boundaries>.

[^2]: Ragnagrok, *first-the-filter-then-the-generator* (MIT) — companion to the
    author's article *First the Filter, Then the Generator*; `core/src/lib.rs`,
    `shell/src/lib.rs`, `core-gate.sh`, `rejected/` at commit `5fa8b81`, cited
    and opened:
    <https://github.com/Ragnagrok/first-the-filter-then-the-generator>; article:
    <https://blog.ragnagrok.com/en/2026-10-26-primero-el-filtro-despues-el-generador>.

[^3]: ricofritzsche, *func-core-feature-example* (MIT) —
    `src/features/track_asset/logic.rs` and
    `src/features/track_asset/handler.rs` at commit `75986f0`, cited and opened:
    <https://github.com/ricofritzsche/func-core-feature-example>.

[^4]: imjacobclark, *funkyrust* — **no license (all rights reserved)**;
    structure described only, zero code copied:
    `solutions/15_functional_core_imperative_shell/src/lib.rs` and `src/main.rs`
    at commit `916010c`: <https://github.com/imjacobclark/funkyrust>.
