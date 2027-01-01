<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/extension-trait-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Extension traits in Rust — the legal way to give types you don't own new methods: your trait, their type, imported on demand; name it `FooExt`, and remember an inherent method added upstream will silently outrank yours

> TL;DR: coherence (an `impl` is legal only when the trait or the type is local)
> forbids inherent impls — traitless `impl` blocks — on foreign types, so Rust's
> extension mechanism is a trait of yours implemented for their type — chainable
> method syntax, opt-in by `use`, one impl covering every type that meets a
> bound; the naming convention is `FooExt`, the semver trick is shipping
> convenience in a separate trait, and the hazard is shadowing: inherent methods
> always win method lookup.

## The problem in unidiomatic Rust

You want `records.mean_quality()` — a method on a type defined somewhere else: a
std collection, a dependency's struct, a primitive. The two reflexes are both
illegal or ugly:

- `impl Vec<Record> { fn mean_quality(&self) … }` — rejected by coherence: an
  `impl` block is only yours when the trait or the type is local to your
  crate.[^1]
- free functions — `mean_quality(&records)` — compile but read inside-out and
  discover not at all; nothing about `records` points the reader to your helper
  ([prefer-methods-over-free-functions](../../../rust-review/references/idioms/prefer-methods-over-free-functions.md)).

The same wall shows up growing your own API: adding a method to a public trait
you published is "a major change" precisely because every downstream
implementation now lacks a required item — so a library that wants richer
convenience methods without breaking its implementors needs somewhere else to
put them.[^3]

## The Rust rendering

The escape hatch is structural, not a hack: define a trait in *your* crate and
implement it for *their* type. Coherence is satisfied (the trait is local), and
callers get real method syntax by bringing the trait into scope — the methods
are opt-in, documented on the trait, and linkable.[^2]

```text
  their crate          our crate                      call site
  ───────────          ─────────                      ─────────
  struct Record        trait QualityExt { … }
       ▲               impl QualityExt                use mycrate::QualityExt;
       └── impl ─────  for  Record { … }  ────────►   rec.mean_quality()
                       (coherence ok: trait is
                        the local half)               methods exist only while
                                                      the trait is in scope
```

One file, two crates' worth of roles:

```rust,warn
mod foreign_fastq {
    // Stands for an upstream crate: we cannot touch this type's impls.
    pub struct Record {
        pub quality: Vec<u8>,
    }
}

// Our crate's contribution: an extension trait for their type.
trait QualityExt {
    fn mean_quality(&self) -> f64;
}

impl QualityExt for foreign_fastq::Record {
    fn mean_quality(&self) -> f64 {
        let phred: f64 = self.quality.iter().map(|&q| (q - 33) as f64).sum();
        phred / self.quality.len() as f64
    }
}

fn main() {
    let rec = foreign_fastq::Record {
        quality: vec![b'F', b'F', b'4'], // Phred+33: 37, 37, 19
    };
    assert_eq!(rec.mean_quality(), (37.0 + 37.0 + 19.0) / 3.0);
    println!("method syntax on a type we do not own");
}
```

The extension need not name one type: blanket-implement over a bound and the
method arrives on every type that satisfies it — the std idiom, and how
`itertools` reaches all iterators at once.[^2] [^5]

```rust,warn
// Blanket extension over a bound: the method appears on every iterator of depths.
trait CoverageExt: Iterator<Item = usize> + Sized {
    fn covered_positions(self, min_depth: usize) -> usize {
        self.filter(|&d| d >= min_depth).count()
    }
}

impl<I: Iterator<Item = usize> + Sized> CoverageExt for I {}

fn main() {
    let depths = vec![0usize, 5, 12, 3];
    assert_eq!(depths.into_iter().covered_positions(5), 2);
    println!("one blanket impl, the method everywhere the bound holds");
}
```

The forbidden move, kept on the record — implementing *someone else's* trait for
*someone else's* type is exactly what coherence exists to stop, because no two
crates could then both claim it:

```rust,ignore
use std::fmt;

// fails: only traits defined in the current crate can be implemented for
// arbitrary types
impl fmt::Binary for Vec<u8> {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "nope")
    }
}

fn main() {}
```

### Naming and shape

RFC 0445 is the convention's source: "prefer adding default methods to existing
traits or prefer generically useful traits to extension traits whenever
feasible"; a true extension trait has "a clear type or trait that they are
extending" and "should be called `FooExt`".[^2] Hence `AsyncReadExt`,
`StreamExt`, `Itertools` — and, to keep the extension honest, libraries seal it
or make the extended trait a supertrait (`trait FooExt: Iterator`), so callers
can use but not implement it ([sealed-trait-in-rust](sealed-trait-in-rust.md),
[declare-supertrait-bounds](../../../rust-review/references/idioms/declare-supertrait-bounds.md)).[^5] The convenience methods land in
`pub use`-able preludes ([expose-prelude-module](../../../rust-review/references/idioms/expose-prelude-module.md)).

The same mechanism, aimed inward, is a semver tool. An unsealed public trait —
one any downstream crate may implement — is a frozen contract: "adding a
non-defaulted trait item" is a major-version change, and even a defaulted
addition is flagged "possibly-breaking" (it can collide with a downstream
inherent method). So crates split the contract from the convenience: a minimal
trait users implement, plus an `Ext` trait the crate implements for every
`T: TheTrait`, which can grow methods in minor versions because nobody
downstream implements it.[^3] A sealed trait is the alternative growth story —
"we are free to add methods to `TheTrait` in a non-breaking release" — and the
two patterns answer the same future-proofing question from opposite directions:
close the implementation set, or move the growing methods into a trait whose
implementation set you already control.[^3]

### The hazard: inherent methods always win

Method lookup probes "T's inherent methods (methods implemented directly on T)"
*before* "methods provided by a visible trait implemented by T".[^4] If upstream
later adds an inherent method with your extension's name — including std, the
day it stabilizes one — every call site silently resolves to theirs, not yours.
Rustc's `unstable_name_collisions` lint exists to warn early: it "detects that
you have used a name that the standard library plans to add in the future",
adding that "once this associated item is added to the standard library, the
ambiguity may cause an error or change in behavior".[^4] [^5] Your
implementation is still reachable as `QualityExt::mean_quality(&rec)`, but the
dot-syntax call sites have moved under you. The mitigations are the
convention's: pick clearly additive names, suffix `Ext` so the trait reads as
yours, and when the *implementation* must be guaranteed rather than merely
convenient, wrap the value in a newtype and own the methods outright
([newtype-in-rust](newtype-in-rust.md)).

Ecosystem lens: blessed.rs recommends `itertools` ("a bunch of useful methods on
iterators that aren't in the stdlib") — its whole API surface *is* an extension
trait, `Itertools`.[^6] The same shape carries async Rust: tokio's
`AsyncReadExt`/`AsyncWriteExt` and futures' `StreamExt`/`FutureExt` are
extension traits over the minimal core traits — you have used the pattern the
moment you called `.read_to_string()` on a tokio file.[^5]

## When it earns its keep

- Methods on foreign types: std collections, dependency structs, primitives —
  the only legal way to get dot syntax there.[^1]
- Growth for a public trait you don't control the implementors of: ship new
  convenience in a blanket `Ext`, keep the core trait frozen.[^3]
- Conditional API surfaces: blanket over `T: SomeBound + OtherBound` and the
  methods exist exactly where they make sense.
- Opt-in surface by design: methods invisible until `use mycrate::MyExt` keeps a
  crate's default namespace small (and glob-free — [no-glob-imports](../../../rust-review/references/idioms/no-glob-imports.md)).

## When the language ate it

- You own the type — a plain inherent `impl` block, no trait, no import
  ceremony; extension traits are for the non-owning case only.
- You own the trait *and* its implementors — seal it and grow the trait in place
  ([sealed-trait-in-rust](sealed-trait-in-rust.md)).
- A private helper no call site wants dot syntax for — a free function; the
  pattern's value is the user-facing surface.
- Guaranteed dispatch — a newtype's methods cannot be outranked by a future
  inherent addition, because the type is yours; `Deref` cannot smuggle the
  shadowing back ([freeze-ownership-with-deref-only-newtype](../../../rust-review/references/idioms/freeze-ownership-with-deref-only-newtype.md)).

## Related

- [extend-foreign-types-via-extension-traits](../../../rust-review/references/idioms/extend-foreign-types-via-extension-traits.md) — the write-time rule: `Ext`
  suffix, blanket bounds, when to choose the newtype instead
- [sealed-trait-in-rust](sealed-trait-in-rust.md) — the other answer to trait growth under semver
- [expose-prelude-module](../../../rust-review/references/idioms/expose-prelude-module.md) — how extension traits get imported in practice
- [newtype-in-rust](newtype-in-rust.md) — the escape from silent shadowing
- [declare-supertrait-bounds](../../../rust-review/references/idioms/declare-supertrait-bounds.md) — tying the extension to what it extends
- [prefer-methods-over-free-functions](../../../rust-review/references/idioms/prefer-methods-over-free-functions.md) — the ergonomics the pattern restores
- [pipeline-composition-in-rust](pipeline-composition-in-rust.md) — where custom combinators are exactly
  extension traits over `Iterator`

## References

[^1]: The Rust Reference — "Implementations" (coherence): an implementation is
    allowed only if the trait is local or at least one of the types involved is
    local ("orphan rule"); E0117:
    <https://doc.rust-lang.org/reference/items/implementations.html>.

[^2]: RFC 0445 — Extension Trait Conventions: "prefer adding default methods to
    existing traits or prefer generically useful traits to extension traits
    whenever feasible. For true extension traits, there should be a clear type
    or trait that they are extending. The extension trait should be called
    `FooExt`"; blanket impls over the extended bound:
    <https://rust-lang.github.io/rfcs/0445-extension-trait-conventions.html>.

[^3]: The Cargo Book — "Semver Compatibility", traits: "Major: adding a
    non-defaulted trait item", "Possibly-breaking: adding a defaulted trait
    item"; together with rust-lang *API Guidelines* (MIT/Apache) — "Sealed
    traits protect against downstream implementations" (C-SEALED): "We are free
    to add methods to `TheTrait` in a non-breaking release even though that
    would ordinarily be a breaking change for traits that are not sealed":
    <https://doc.rust-lang.org/cargo/reference/semver.html>,
    <https://github.com/rust-lang/api-guidelines/blob/main/src/future-proofing.md>.

[^4]: The Rust Reference — "Method-call expressions": lookup order per candidate
    type is "1. T's inherent methods (methods implemented directly on T). 2. Any
    of the methods provided by a visible trait implemented by T":
    <https://doc.rust-lang.org/reference/expressions/method-call-expr.html>. The
    lint cited in the body is the rustc book's `unstable_name_collisions` (warn
    by default, part of `future_incompatible`): "The `unstable_name_collisions`
    lint detects that you have used a name that the standard library plans to
    add in the future":
    <https://doc.rust-lang.org/rustc/lints/listing/warn-by-default.html#unstable-name-collisions>.

[^5]: Comprehensive Rust — "Extension traits" pages: naming an extension trait
    after the extended trait with the `Ext` suffix, making the extended trait a
    supertrait to prevent outside implementations, and the orphan-rule framing;
    ecosystem examples `AsyncReadExt` (tokio), `StreamExt`/`FutureExt`
    (futures):
    <https://google.github.io/comprehensive-rust/idiomatic/leveraging-the-type-system/extension-traits/extending-other-traits.html>.

[^6]: blessed.rs — *Crates for experienced Rust developers*: "Iterator helpers:
    itertools — a bunch of useful methods on iterators that aren't in the
    stdlib" (accessed 2026-12-30): <https://blessed.rs/crates>,
    <https://docs.rs/itertools>.
