# Tune the release profile before calling a binary performance-critical

> TL;DR: stock `release` already runs `opt-level = 3` but ships `lto =
> false` with 16 codegen units — the cross-crate wins come from the knobs:
> ship with `lto = "fat"` (or `"thin"` when link time bites),
> `codegen-units = 1`, `strip = "symbols"`, a conscious `panic` choice,
> and treat PGO as the next rung, not the first.

## Use when / avoid when

Use when:

- Building a shipping, performance-critical binary: the knobs below are
  routinely worth 10–20%; prove it with `hyperfine` on before/after
  builds and keep the numbers.
- CI needs a middle tier: `lto = "thin"` with the default 16 codegen
  units buys most of the cross-crate wins at moderate link time.

Avoid when:

- You are publishing a library: Cargo ignores `[profile.*]` from
  dependency crates, and `panic = "abort"` there breaks consumers who
  unwind — profile choices belong to the binary owner.
- The iteration loop matters more than the runtime: fat LTO plus a
  single codegen unit turns seconds of build into minutes.

| Knob | Default | Shipped choice | Cost |
|---|---|---|---|
| `lto` | `false` | `"fat"` (`"thin"` for CI) | link time |
| `codegen-units` | `16` | `1` | compile time and RAM |
| `panic` | `"unwind"` | `"abort"` if unwinding is unused | `catch_unwind`, `cargo test --release` |
| `strip` | `"none"` (and `debug = false`) | `"symbols"` once `debug = true` for profilers | symbolized backtraces |

## After that: PGO

If a tuned profile still misses the target, profile-guided optimization
is the next rung: instrument with `-Cprofile-generate`, run a
representative workload, merge with `llvm-profdata`, rebuild with
`-Cprofile-use` (sample-based `-Cprofile-sample-use` skips the
instrumented run). The `cargo-pgo` wrapper automates the dance but is a
maintained third-party fork, so pin it like any build dependency.

## Idiomatic

```toml
# Cargo.toml of a shipping binary
[profile.release]
lto = "fat"          # cross-crate inlining, dead code, devirtualization
codegen-units = 1    # one LLVM unit sees the entire crate
panic = "abort"      # only while unwinding is not part of the product
strip = "symbols"    # shed weight the runtime never reads

# Fast-feedback tier for local iteration
[profile.release-dev]
inherits = "release"
lto = "thin"
codegen-units = 16
```

## Non-idiomatic

```toml
# Cargo.toml of a performance-critical binary
[profile.release]
# "release is already optimized" — the stock profile is opt-level 3
# with no LTO and 16 codegen units: cross-crate calls stay real calls
# and each LLVM unit sees only a slice of the crate.
opt-level = 3
```

Worse: `opt-level = 3` alone keeps every crate boundary opaque — no
cross-crate inlining, no whole-program dead-code elimination — leaving
the same 10–20% on the table that `lto` and `codegen-units = 1` were
worth. The mirror mistake is just as bad: a published *library* setting
these keys changes nothing for downstream users (Cargo honors profiles
only from the workspace root) while `panic = "abort"` poisons anyone
who needs unwinding. Tune where the binary is built.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rules `opt-lto-release`,
  `opt-codegen-units`, `perf-release-profile`, `opt-pgo-profile` —
  https://github.com/leonardomso/rust-skills
- The Cargo Book, profiles — https://doc.rust-lang.org/cargo/reference/profiles.html
