# Personal crate policy

The owner's bar, applied on every rust-crates run. Idiom notes cited here
resolve under `../../rust-review/references/idioms/`.

- `anyhow` only in binary crates; every library exposes a concrete
  thiserror-style domain error enum — an erased error never crosses a
  library boundary (`concrete-error-types-not-erased.md`,
  `domain-error-enum-per-crate.md`).
- `cargo audit` and `cargo machete` run in CI; their findings are
  BLOCK-level: unfixed advisory = BLOCK, flagged unused dep = remove it.
- No wildcard re-exports from the lib root: no `pub use foo::*;` — re-export
  items by name (`no-glob-imports.md`).
- Workspace layout: one workspace at the repo root; shared deps pinned once
  in `[workspace.dependencies]`, members inherit via
  `<crate> = { workspace = true }`.
- Edition 2024 in every crate; omit `resolver` (edition 2024 defaults to
  resolver `"3"`) or set `resolver = "3"` at the workspace root — never
  `resolver = "2"`.
- `rust-toolchain.toml` pins the exact toolchain; published crates also
  declare `rust-version` (MSRV), so a build does not depend on whichever
  toolchain the machine happens to have.
- A new dependency states its reason and expected compile-time impact in
  the change that adds it; no statement = finding.
