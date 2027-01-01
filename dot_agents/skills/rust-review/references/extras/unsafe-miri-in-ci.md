# Run `cargo miri test` in CI for every crate that contains `unsafe`

> TL;DR: Miri is the only tool that detects undefined behaviour
> *dynamically*, at test time: out-of-bounds, use-after-free, reads of
> uninitialized memory, provenance violations, and aliasing-model
> (Stacked/Tree Borrows) breaks. If a crate compiles any `unsafe`, its
> test suite runs under `cargo miri test` in CI.

## Use when / avoid when

Use when:

- Any crate with `unsafe` reaches CI: std runs Miri in CI before merging
  changes that touch unsafe code; a hand-audited `assume_init` deserves
  the same evidence as a hand-audited query.
- Choosing flags: `-Zmiri-strict-provenance` also rejects pointer casts
  that break the provenance model; `-Zmiri-tree-borrows` opts into the
  newer aliasing model.
- Budgeting CI time: Miri interprets, so runs are 100–1000× slower —
  gate it to the unsafe-heavy crate, or run a targeted unit-test subset
  in a separate, slower job.

Avoid when:

- The crate is pure-safe: Miri adds cost without coverage
  ([forbid-unsafe-crate-wide](../idioms/forbid-unsafe-crate-wide.md)).
- Treating a green run as *proof*: Miri explores only the executions
  your tests reach; it validates the contracts written per
  [document-unsafe-preconditions](../idioms/document-unsafe-preconditions.md),
  it cannot invent them. Containment keeps the surface — and the CI
  minutes — small
  ([contain-unsafe-in-minimal-module](../idioms/contain-unsafe-in-minimal-module.md)).

## Idiomatic

```yaml
# .github/workflows/miri.yml — nightly, warm sysroot, strict provenance.
name: Miri
on: [push, pull_request]
jobs:
  miri:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: |
          rustup toolchain install nightly --component miri
          rustup override set nightly
          cargo miri setup
      - run: cargo miri test --all-features
        env:
          MIRIFLAGS: "-Zmiri-strict-provenance"
```

The class of bug only Miri finds — plain `cargo test` passes this:

```rust
fn main() {
    let mut data = vec![1u8, 2, 3];
    let ptr = data.as_mut_ptr();
    data.push(4); // may reallocate: `ptr` dangles here
    // Miri aborts: the borrow it recorded for `ptr` was invalidated by
    // `push`. Native builds read still-mapped stale memory and pass.
    assert_eq!(unsafe { *ptr }, 1);
}
```

## Non-idiomatic

```yaml
# CI that tests but never interprets: the unsafe code ships on the
# strength of whatever memory layout the native build happened to get.
name: Test
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: cargo test --all-features
```

What Miri cannot do: prove the *absence* of UB, or exercise paths no
test calls — a `// SAFETY:` comment with no test on either side of it is
the contract Miri never sees. Pin a dated nightly
(`rust-toolchain.toml`) when CI must be reproducible; Miri is nightly-only.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rule `unsafe-miri-ci` — https://github.com/leonardomso/rust-skills
- The Miri book — https://doc.rust-lang.org/nightly/miri/index.html
