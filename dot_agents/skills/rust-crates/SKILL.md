---
name: rust-crates
description: Rust crate choices distilled from blessed.rs — the community pick per job by category (CLI, errors, serialization, async/networking, databases, observability, terminal output, testing tooling) with alternatives, the anyhow-vs-thiserror split, workspace layout, and dependency hygiene with cargo-audit, cargo-machete and cargo-deny. Use when choosing a crate for a job, adding a dependency, or reviewing Cargo.toml.
---

# rust-crates

Choose the community-standard crate for each job — one pick per job, not a
shortlist — keep the dependency graph auditable, and apply the error split:
`anyhow` in binaries, `thiserror` in libraries. Load this before adding any
dependency and when reviewing a `Cargo.toml`. Idiom notes cited below resolve
under `../rust-review/references/idioms/`.

## Quick table — crate choice by job

Distilled from blessed.rs's first recommendations by category; see
[blessed.rs](https://blessed.rs/) for the full catalogue and the notes behind
each pick. One row, one pick; alternatives appear only where the source says
the choice depends on context. Deviating requires a stated reason; a silent
substitute is a review finding.

| Category | Job | Pick | Alternatives / note |
| --- | --- | --- | --- |
| Common | Random numbers | `rand` | `fastrand` for simple non-cryptographic needs |
| Common | Time and date | `jiff` | blessed.rs weakly recommends it; `chrono` is soft-deprecated upstream; `time` for widest ecosystem integration |
| Common | Regex | `regex` | `fancy-regex` if backtracking features are required |
| Common | UUIDs | `uuid` | |
| Common | Temporary files | `tempfile` | |
| Common | Gzip compression | `flate2` | |
| Common | Insertion-ordered map | `indexmap` | |
| Common | Small stack-allocated arrays | `smallvec` | `arrayvec`, `tinyvec` |
| Common | HTTP requests | `reqwest` | `ureq` for a light synchronous client |
| Common | Config files | `toml` + `serde` | |
| Errors | Error handling in binaries | `anyhow` | `color-eyre` for rich reports |
| Errors | Error definitions in libraries | `thiserror` | |
| Logging | Logging facade | `tracing` | `log` for the older facade |
| Logging | Subscriber | `tracing-subscriber` | companion to `tracing`; blessed.rs lists the facade only |
| Serialization | Format-agnostic serialization | `serde` | `serde_json` for JSON, `toml` for config |
| Async | Async runtime | `tokio` | `futures-executor`, `smol` |
| Networking | HTTP types | `http` | |
| Networking | HTTP server | `axum` | `actix-web` |
| Networking | HTTP client | `reqwest` | `ureq` |
| Networking | Low-level HTTP | `hyper` | |
| Networking | gRPC | `tonic` | |
| Networking | WebSockets | `tokio-tungstenite` | `async-tungstenite` |
| Databases | SQL (multi-backend) | `sqlx` | `diesel`, `sea-orm` for ORM style |
| Databases | Postgres | `tokio-postgres` | `sqlx` if already using it |
| Databases | SQLite | `rusqlite` | `sqlx` for async |
| Databases | Redis | `redis` | |
| CLIs | Argument parsing | `clap` (with `derive`) | `lexopt`, `pico-args` for minimal CLIs |
| CLIs | Directory walking | `ignore` / `walkdir` | `ignore` honors gitignore rules |
| CLIs | Globbing | `globset` | |
| CLIs | Progress indicators | `indicatif` | |
| CLIs | Coloured output | `termcolor` | |
| CLIs | TUI | `ratatui` | with `crossterm` |
| CLIs | Interactive prompts | `inquire` | |
| CLIs | Table output | `tabled` | owner pick — not in blessed.rs |
| Testing | Test runner and snapshots | `cargo-nextest` + `insta` | `assert_eq!` / `assert!` need no assert crate |
| Testing | Benchmarking | `criterion` | `divan`, `gungraun`, `hyperfine` |
| Concurrency | Channels | `crossbeam-channel` / `flume` | `tokio` channels in async code |
| Concurrency | Parallel computation | `rayon` | |
| Concurrency | Concurrent map | `dashmap` | `papaya` |
| Concurrency | Mutex | `parking_lot` | std `Mutex` when std is enough |
| Language extensions | Iterator helpers | `itertools` | |
| Language extensions | Safe type casts | `bytemuck` / `zerocopy` | |
| Language extensions | Bitflags | `bitflags` | |
| Cryptography | Password hashing | `argon2` | `scrypt`, `bcrypt` |
| Cryptography | General-purpose hashing | `blake3` / `sha2` | |
| Cryptography | TLS / SSL | `rustls` | `native-tls` when platform trust store is required |

For categories not listed (GUI, game development, FFI, broader cryptography,
OS-specific APIs), consult blessed.rs directly rather than guessing.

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
  copies. Skip with a note if cargo-deny is not installed.
- New dependencies must earn their compile time. Prefer std; a new crate
  needs a stated reason — reuse by a second consumer, or a capability std
  does not ship (same bar as a new crate in
  `../rust-architecture/references/taste.md`).

## Cargo.toml layout

- One workspace at the repo root: `[workspace] members = [...]` lists every
  crate; no manifest lives outside it.
- `edition = "2024"` in every crate. Omit `resolver` (edition 2024 already
  defaults to resolver `"3"`) or set `resolver = "3"` once in the workspace
  root; never set `resolver = "2"` (it opts out of resolver 3's behavior).
- Pin shared deps once in `[workspace.dependencies]`; members inherit with
  `serde = { workspace = true }`. Version drift between members is a finding.
- `rust-toolchain.toml` at the repo root pins the exact toolchain so every
  machine builds identically. Published crates also declare `rust-version`
  (MSRV) — see `../rust-review/references/extras/proj-msrv-declare.md`.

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
