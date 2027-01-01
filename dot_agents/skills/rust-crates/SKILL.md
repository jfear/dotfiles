---
name: rust-crates
description: Rust crate choices distilled from blessed.rs: the community pick per job (clap, serde, anyhow vs thiserror policy, async runtime, observability, testing stacks) plus dependency hygiene with cargo-audit, cargo-machete and cargo-deny. Use when choosing a crate for a job, adding a dependency, or reviewing Cargo.toml.
---

# rust-crates

Choose the community-standard crate for each job — one pick per job, not a
shortlist — keep the dependency graph auditable, and apply the error split:
`anyhow` in binaries, `thiserror` in libraries. Load this before adding any
dependency and when reviewing a `Cargo.toml`. Idiom notes cited below resolve
under `../rust-review/references/idioms/`.

## Quick table — crate choice by job

One row, one pick. Deviating requires a stated reason; a silent substitute is
a review finding.

| Job | Pick |
| --- | --- |
| CLI arg parsing | `clap` (with `derive`) |
| Error handling (binaries) | `anyhow` (context via `anyhow::Context`) |
| Error definitions (libraries) | `thiserror` |
| Serialization | `serde` (+ `serde_json` for JSON) |
| Async runtime | `tokio` |
| Async testing | `#[tokio::test]` (no separate crate) |
| Regex | `regex` |
| Logging facade | `tracing` |
| Logging subscriber | `tracing-subscriber` |
| Time/date | `chrono` (`time` if you prefer its API — record the choice) |
| UUID | `uuid` |
| Random | `rand` |
| HTTP client | `reqwest` |
| Testing assertions | `assert_eq!` / `assert!` — no external assert crate by default |
| Benchmarking | `criterion` |
| Table output (CLI) | `tabled` |
| Config files | `toml` (+ `serde`) |

## Error split

1. Binaries use `anyhow`: `main` returns `anyhow::Result<ExitCode>` (from
   `std::process`); attach context with `anyhow::Context` at every fallible
   hand-off.
2. Libraries define errors with `thiserror`: one domain error enum per crate,
   `#[derive(thiserror::Error)]`, `#[from]` for source chaining
   (`domain-error-enum-per-crate.md`).
3. `anyhow::Error` never crosses a public library boundary: a public `Result`
   names its concrete error enum so dependents can match variants; erase to
   a trait object only at the binary root
   (`concrete-error-types-not-erased.md`).

## Dependency hygiene

```
cargo audit          # vulnerable deps
cargo machete        # unused deps
cargo deny check     # licenses + bans
```

- `cargo audit`: unfixed advisory = BLOCK; fixed advisory = bump the version.
  Skip with a note if cargo-audit is not installed.
- `cargo machete`: remove every dependency it flags (or start using it).
- `cargo deny check`: license/ban findings = BLOCK. Keep the `deny.toml` at
  the workspace root — one file for the whole workspace, never per-crate
  copies.
- New dependencies must earn their compile time. Prefer std; a new crate
  needs a stated reason — reuse by a second consumer, or a capability std
  does not ship (same bar as a new crate in
  `../rust-architecture/references/taste.md`).

## Cargo.toml layout

- One workspace at the repo root: `[workspace] members = [...]` lists every
  crate; no manifest lives outside it.
- `edition = "2024"` in every crate; `resolver = "2"` once in the
  workspace root (it is a root-only key).
- Pin shared deps once in `[workspace.dependencies]`; members inherit with
  `dep = { workspace = true }`. Version drift between members is a finding.
- `rust-toolchain.toml` at the repo root pins the exact toolchain so every
  machine builds identically.

## Crate structure

- Prefer small single-purpose crates — the crate is the unit of reuse,
  compilation, and versioning; weigh the note's caveats before splitting
  (`prefer-small-single-purpose-crates.md`).
- Public types whose domain genuinely evolves carry `#[non_exhaustive]`
  — skip it when a major-version bump on extension is acceptable,
  consumers have no action for an unknown variant, or the type is a
  data-transfer struct built by literal (`mark-public-types-non-exhaustive.md`).
- A published crate gates serde impls behind a feature named exactly
  `serde`; a private crate does not bother
  (`gate-serde-impls-behind-feature.md`).
- Remote-shaped wire formats get their own private serde structs; a type
  you own whose shape *is* the wire format may carry serde directly
  (`keep-serde-types-local.md`).
- Expose a `prelude` module for ergonomic imports
  (`expose-prelude-module.md`).
- Published types are `Send + Sync` — dependents will spawn them onto
  threads; a non-`Send` public type must say so
  (`keep-published-types-send-sync.md`).
- Heterogeneous implementors you do not own: `dyn Trait` collections —
  the collection-level exception to concrete-type maximalism, not an
  error-type license; a set you own stays an enum
  (`use-dyn-for-heterogeneous-collections.md`).

## Cross-skill pointers

- Entry: `../rust-taste/SKILL.md` Gate 4 consults this table before any new
  dependency.
- Findings escalate to `../rust-review/SKILL.md`; report each one citing its
  rule slug, e.g. `../rust-review: concrete-error-types-not-erased`.
- Structural crate-split questions go to `../rust-architecture/SKILL.md`;
  this skill decides crate *choice*, not dependency direction.
