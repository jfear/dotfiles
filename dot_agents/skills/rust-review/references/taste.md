# Personal review-enforcement policy

The owner's bar, applied on every rust-review run. One rule per bullet; each
states what the reviewer must verify. These are findings regardless of what
the diff "meant" to do.

- Clippy pedantic always: the review bar is
  `cargo clippy --all-targets --all-features -- -W clippy::pedantic -D warnings`
  exiting 0 (`-W` promotes the group, `-D warnings` denies it — verified
  against clippy). Verify the run happened; a review without it is invalid.
- Lint policy placement: `-D warnings` lives in the review/CI command, not in
  crate source. A blanket `#![deny(warnings)]` in a published crate is a
  finding; library roots may deny only *named* lints
  (keep-lint-policy-out-of-crate-source).
- Suppressions carry their justification: every `#[allow]` has an adjacent
  reason comment and the narrowest possible scope; prefer `#[expect]` over
  `#[allow]` (corpus silent on the pair — owner policy, not a note claim).
- Every public trait, struct, enum and fn carries a doc comment, and
  nontrivial public API carries doc examples — examples are compiled and
  tested, so a missing example is a missing test: that is the discovery bar.
- Workspace layout: crates split into logical compilation units; a single
  mega-crate for a multi-concern project is a finding ->
  prefer-small-single-purpose-crates (weigh its dependency-hell caveat).
- `anyhow` only in binary crates; libraries expose thiserror-style concrete
  error enums — verify erased error types never cross a library boundary
  (concrete-error-types-not-erased, domain-error-enum-per-crate).
- Test layering visible in the diff: integration/e2e tests preferred over
  unit-only coverage of the same logic; detail in `../rust-testing`.
- No secrets, no absolute personal paths (`/home/<user>/…`) in committed
  files; found either = BLOCK, treat the secret as compromised and rotate.
