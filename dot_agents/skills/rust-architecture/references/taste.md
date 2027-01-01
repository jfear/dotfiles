# Personal workspace-layout policy

The owner's architecture bar, applied on every rust-architecture decision.
The reasoning lives in the cited notes; this file states the default only.
Architecture notes resolve under `architecture/`; idiom notes cited here use
their repo-relative path.

- Workspace layout: split crates into logical compilation units when the
  project has multiple concerns (a one-shot tool stays plain modules — see the
  YAGNI step in `../SKILL.md`) — the crate
  is the unit of reuse, compilation, and versioning, so focused crates give
  fast parallel/incremental builds and dependency edges a reviewer can
  actually read
  (`../../rust-review/references/idioms/prefer-small-single-purpose-crates.md`;
  weigh its dependency-hell caveat before splitting shared types across
  edges).
- A new crate needs a stated reason: reuse by a second consumer, or a
  dependency direction that must be compiler-enforced
  (architecture/dependency-rule-family-compared.md) — "the brand is the report you file
  afterwards" (architecture/dependency-rule-family-compared.md).
- No architecture brand names in module or directory names without the
  dependency rule behind them: `ports/`, `adapters/`, `domain/` folders no
  crate edge or `cargo metadata` test defends are the vocabulary tax with
  nothing bought (architecture/dependency-rule-family-compared.md §When NOT;
  architecture/vertical-slice-in-rust.md's brand-at-honorary-grade evidence).
- Core logic pure by default, I/O at the edge: FCIS is the default inside a
  CLI tool; keep pure functions, skip the extra crate until the boundary
  must be *enforced* — then a dependency-free `no_std` core crate, not a
  diagram (architecture/fcis-in-rust.md).
