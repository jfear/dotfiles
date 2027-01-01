# Declare `rust-version` in Cargo.toml and gate the MSRV in CI

> TL;DR: `package.rust-version` is the MSRV promise: Cargo errors
> clearly on a too-old toolchain, the MSRV-aware resolver (`resolver =
> "3"`, the edition-2024 default) stops transitive dependencies from
> silently raising the floor, and clippy's `incompatible_msrv` lint
> switches on. `rust-toolchain.toml` pins what development machines
> use — it promises nothing to users. A CI job on the floor keeps the
> promise.

## Use when / avoid when

Use when:

- Publishing anything: an undeclared MSRV means no contract with
  downstream users and no way to catch regressions.
- Choosing the floor: the oldest stable your users realistically run
  (distro packages, corporate freeze windows). Not lower than needed —
  a lower floor admits older, buggier dependencies; edition 2024
  itself needs 1.85, so that is the floor of any 2024 crate.
- Adding the CI gate: one job installing exactly the floor toolchain
  and running `cargo check --all-features --locked`.
- Raising the floor later: a semver-minor change for libraries —
  changelog it; `cargo-msrv` finds the real floor automatically.

Avoid when:

- Treating `rust-toolchain.toml` as the declaration: it only picks
  the toolchain rustup uses in this checkout, invisible to anyone
  consuming the crate.
- Leaving resolution MSRV-unaware: without a declared `rust-version`,
  `cargo update` happily selects dependencies whose own floor is
  above your toolchain.

## Idiomatic

```toml
[package]
name = "my-crate"
version = "0.1.0"
edition = "2024"
# The promise: the oldest stable toolchain this crate supports.
rust-version = "1.85"

[workspace]
# resolver = "3" is the edition-2024 default and makes resolution
# MSRV-aware: cargo prefers dependency versions whose own declared
# floor fits, so a transitive bump cannot raise it silently.
resolver = "3"
```

```yaml
# .github/workflows/msrv.yml (job steps) — the gate: build on the floor.
- uses: dtolnay/rust-toolchain@master
  with:
    toolchain: "1.85"
- run: cargo check --all-features --locked
```

## Non-idiomatic

```toml
[package]
name = "my-crate"
version = "0.1.0"
edition = "2024"
# No rust-version anywhere. A user on an older toolchain gets a
# cryptic feature or type error deep in the crate instead of
# "requires rustc 1.85 or later", the resolver cannot steer around
# too-new dependencies, and CI has no floor to test against.
```

```toml
# rust-toolchain.toml pins the development toolchain for this
# checkout. It complements rust-version; it never replaces it.
[toolchain]
channel = "stable"
```

Worse: without the declaration the real MSRV drifts upward with every
`cargo update`, and the breakage surfaces on a user's machine months
later as an error naming neither the dependency that raised the floor
nor the version they need. The declaration costs one line and buys
clear errors, MSRV-aware resolution (tuned by
`resolver.incompatible-rust-versions`), and clippy's
`incompatible_msrv` check for std APIs ahead of your own floor.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rule `proj-msrv-declare` — https://github.com/leonardomso/rust-skills
- The Cargo Book, rust-version — https://doc.rust-lang.org/cargo/reference/rust-version.html
