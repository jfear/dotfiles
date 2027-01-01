# Turn on the silent-failure lints: `unexpected_cfgs` and `missing_docs`, configured in `[lints]`

> TL;DR: a feature-name typo (`feature = "json_"`) compiles with zero
> warnings and silently deletes the gated code; `unexpected_cfgs` (since
> Rust 1.80) turns that typo into a warning, custom cfgs declared via
> `check-cfg`. `missing_docs` covers undocumented public API. Both live
> in `[workspace.lints]`, inherited with `[lints] workspace = true`.

## Use when / avoid when

Use when:

- Any crate ships features: `unexpected_cfgs` knows declared feature
  names automatically; list custom ones via `check-cfg` in `[lints.rust]`.
- Publishing a library: `missing_docs = "warn"` makes every public item
  — struct, field, trait method — prove it has a doc comment.
- Working in a workspace: inheritance is never automatic — every member
  needs `[lints] workspace = true` (`missing_lints_inheritance` flags
  forgetters); a member may then relax one level, reviewably.

Avoid when:

- Repeating levels in each member's `[lints]` table: the workspace
  table exists so policy drift is a one-line diff — the per-item story
  lives in [lint-expect-over-allow](lint-expect-over-allow.md).
- Waiting for `deny` courage: start at `warn`, fix, promote — and the
  blanket shortcut stays out of source either way
  ([keep-lint-policy-out-of-crate-source](../idioms/keep-lint-policy-out-of-crate-source.md)).

## Idiomatic

```toml
# Workspace root Cargo.toml — policy in one place.
[workspace.lints.rust]
# Feature typos stop compiling silently; list custom cfgs by hand.
unexpected_cfgs = { level = "warn", check-cfg = ['cfg(coverage_nightly)'] }
# A public API crate: every `pub` item carries a doc comment.
missing_docs = "warn"
```

```toml
# member/Cargo.toml — inheritance is explicit, never automatic.
[lints]
workspace = true
```

```rust
/// Renders the ticket as JSON; Cargo registers the declared feature.
#[cfg(feature = "json")]
pub fn to_json(id: u64) -> String {
    format!("{{\"id\":{id}}}")
}

/// A conference ticket.
pub struct Ticket {
    /// The reservation identifier.
    pub id: u64,
}
```

## Non-idiomatic

```toml
# No [workspace.lints] table; members invent their own — or nothing.
```

```rust
// Typo: `json_` is not a declared feature. Without `unexpected_cfgs`
// this compiles clean and `to_json` silently vanishes from every build
// — the symptom is "cannot find function" in a crate that provides one.
#[cfg(feature = "json_")]
pub fn to_json(id: u64) -> String {
    format!("{{\"id\":{id}}}")
}

// No `missing_docs`, and these public items ship undocumented anyway:
// the source code becomes the only API reference.
pub struct Ticket {
    pub id: u64,
}
```

Both lints catch code that quietly stops existing. The cfg typo is
nastier: it survives review (the line looks right) and CI (the build is
green); only `check-cfg` catches it.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rules `lint-cfg-check`, `lint-missing-docs`, `lint-workspace-lints` — https://github.com/leonardomso/rust-skills
- The Cargo Book, lints table — https://doc.rust-lang.org/cargo/reference/manifest.html#the-lints-section
