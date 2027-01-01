# extras/ — gap-fill notes

Notes for topics the `../idioms/` corpus does not cover: async tasks,
channels, low-level concurrency, performance and memory habits, numeric
correctness, serde wire formats, tracing-based observability, unsafe
deep-dives (MaybeUninit, Miri, the Rust 2024 FFI boundary, manual
`Send`/`Sync`), rustdoc contracts, naming, lint policy, and Cargo
project structure. Adapted from
[leonardomso/rust-skills](https://github.com/leonardomso/rust-skills)
(commit `0e94a9e`, MIT); rule bodies rewritten, not copied.

## Index

- **Async** — async-cancel-safety, async-select-racing, async-spawn-blocking,
  async-spawn-bounds, async-structured-concurrency, async-trait-dyn-cost,
  async-channel-shapes
- **Concurrency** — conc-scoped-threads, conc-atomic-ordering,
  conc-rayon-data-parallel
- **Perf & memory** — perf-profile-before-optimizing, perf-release-profile,
  opt-inline-and-cold, opt-cache-friendly-layout, mem-reuse-allocations,
  mem-box-large-enum-variants, mem-small-collection-tier
- **Numerics** — num-widen-free-narrow-checked, num-nonzero-and-clamp,
  num-float-total-cmp
- **Serde & wire formats** — serde-wire-compat, serde-enum-representation,
  serde-custom-with-field, serde-validate-on-deserialize
- **Observability** — obs-structured-fields, obs-error-chain-once,
  obs-no-secrets-in-logs, obs-library-facade, tracing-instrument-spans
- **Unsafe** — unsafe-2024-extern-blocks, unsafe-use-maybeuninit,
  unsafe-manual-send-sync, unsafe-miri-in-ci
- **Rustdoc** — rustdoc-error-panic-safety-sections (reopens the corpus-cut
  `doc-section-headings-panics-errors`), rustdoc-links-and-examples
- **Naming & lint policy** — name-no-weasel-words, lint-expect-over-allow,
  lint-cfg-check-and-missing-docs
- **Project layout & Cargo** — proj-lib-main-split, proj-features-additive,
  proj-dependency-cooldown, proj-msrv-declare

## How to use

Same as the idioms notes: read the whole note before applying it — the
Use when / avoid when section, not the TL;DR, decides applicability.

## License

See [LICENSE-notes.md](LICENSE-notes.md); each note cites its upstream rule id.
