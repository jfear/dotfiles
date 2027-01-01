<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/avoid-monomorphization-at-crate-boundaries.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Avoid monomorphization at crate boundaries where concrete types suffice

> TL;DR: at a crate boundary, a generic parameter recompiles the whole body once
> per caller type; take the concrete type (`&Path`), or keep the generic
> ergonomic in a one-line shim that forwards to a non-generic core.

## Use when / avoid when

Use concrete types when:

- You are defining the boundary between crates, or between modules a lot of code
  links against, and the body is substantial — rust-analyzer's rule opens:
  "Avoid making a lot of code type parametric, *especially* on the boundaries
  between crates."
- You are adding `impl AsRef<Path>` to an internal helper only to spare callers
  a written `.as_ref()`: "Avoid `AsRef` polymorphism, it pays back only for
  widely used libraries" (rust-analyzer).
- Compile time of the whole workspace is the resource you are spending:
  monomorphization is per-crate, so "Compile time **does not** obey this rule --
  all code has to be compiled", while only a hot fraction of code earns the
  runtime win.

Avoid concrete types (keep the generic) when:

- The call path is hot: api-guidelines C-GENERIC lists "static dispatch and
  optimization" (calls resolve to the concrete type at compile time) among
  generics' advantages — where the 20% of hot code lives, specialization is
  exactly what you paid for.
- You are writing the widely used library itself, where each instantiation is
  amortized over many users; `File::open(AsRef<Path>)` is that trade made by
  std.
- The parameter carries identity, not flexibility — protocol state encoded in a
  type ([encode-typestate-in-generic-parameter](encode-typestate-in-generic-parameter.md)) — erasing it loses compile
  guarantees, not just speed.

## Idiomatic

```rust,run
use std::path::Path;

// Thin generic shim: only this line monomorphizes per caller type.
fn frobnicate(mut callback: impl FnMut()) {
    frobnicate_impl(&mut callback);
}

fn frobnicate_impl(callback: &mut dyn FnMut()) {
    // lots of code belongs here; compiled once, for every caller
    callback();
    callback();
}

// Concrete boundary instead of `AsRef` polymorphism.
fn label(path: &Path) -> String {
    path.display().to_string()
}

fn main() {
    let mut count = 0;
    frobnicate(|| count += 1);
    frobnicate(|| println!("second caller type, same compiled core"));
    let file = std::path::PathBuf::from("data/raw.csv");
    assert_eq!(label(&file), "data/raw.csv");
    assert_eq!(count, 2);
}
```

## Non-idiomatic

```rust
use std::path::Path;

// A substantial body behind an `AsRef` shim: every caller type instantiates
// the whole function again, in every crate that uses it.
fn label(path: impl AsRef<Path>) -> String {
    let path = path.as_ref();
    let stem = path.file_stem().unwrap_or_default().to_string_lossy();
    let extension = path.extension().unwrap_or_default().to_string_lossy();
    format!("{stem} has extension {extension}")
}

fn main() {
    assert_eq!(label("raw.csv"), "raw has extension csv");
    let owned = String::from("notes.md");
    assert_eq!(label(owned), "notes has extension md");
}
```

Worse, per rust-analyzer's accounting: `&str` and `String` call sites here are
two compilations of the body, and the count grows across every crate that uses
the helper — "for each instantiation of a generic function with concrete types,
the function is compiled afresh, *per crate*". The ergonomic gain is one omitted
`.as_ref()`; rust-analyzer's verdict is that only widely used libraries recoup
that. The idiomatic shape keeps both halves: callers still write
`frobnicate(|| ...)` with any closure type, but the body sits behind a
`&mut dyn FnMut()` core that compiles exactly once.

The other camp, fairly stated: api-guidelines C-GENERIC pushes the opposite
default — "the fewer assumptions a function makes about its inputs, the more
widely usable it becomes" — and credits generics with reusability, inlining,
inline layout (fields stored inline, no indirection), inference, and precise
types. It is not silent on cost: its own disadvantage list names code size,
which "must be weighed against the performance benefits of static dispatch", and
signature verbosity. The dispute is a weighting disagreement over the same
machinery, resolved mostly by audience: C-GENERIC speaks for APIs published to
strangers ([generics-minimize-parameter-assumptions](generics-minimize-parameter-assumptions.md)), this rule speaks for
everyone's compile times.

## Related

- [generics-minimize-parameter-assumptions](generics-minimize-parameter-assumptions.md) — the other side of the same
  trade-off: narrow bounds as flexibility, api-guidelines' side
- [prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) — static dispatch first,
  except for open sets; this rule adds when *not even* to specialize
- [use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md) — `dyn` here buys compile time;
  there it buys a collection generics cannot express
- [accept-borrowed-types-in-signatures](accept-borrowed-types-in-signatures.md) — `&Path` is concrete *and* coercible;
  the middle ground this rule points at
- [keep-public-traits-object-safe](keep-public-traits-object-safe.md) — the `dyn` core only compiles if the trait
  stays object-safe

## Sources

Upstream: <https://github.com/rust-lang/rust-analyzer> ,
<https://github.com/rust-lang/api-guidelines>

- rust-analyzer — docs/book/src/contributing/style.md, "Avoid Monomorphization":
  avoid type-parametric code at crate boundaries; the `frobnicate` shim into a
  `&mut dyn FnMut()` core; "Avoid `AsRef` polymorphism, it pays back only for
  widely used libraries"; rationale — per-crate monomorphization, runtime
  follows 80/20, compile time does not
- api-guidelines — src/flexibility.md, C-GENERIC (counter-position): generics
  minimize assumptions; advantages (reusability, static dispatch and
  optimization, inline layout, inference, precise types); disadvantages concede
  code size and signature verbosity — the very costs this rule weights heaviest
  at boundaries
