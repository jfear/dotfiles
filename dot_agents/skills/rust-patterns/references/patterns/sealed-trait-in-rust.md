<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/sealed-trait-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Sealed trait in Rust — not architecture but semver armor: three lines of privacy keep a published trait's implementation set in-crate, so the trait can grow without breaking anyone

> TL;DR: make the public trait require a supertrait (a trait implementors must
> also implement) that lives in a private module
> (`pub trait T: private::Sealed`); downstream code can call it and bound on it
> but cannot name `Sealed`, so only your crate implements `T` — and a new
> required method on `T` stops being a breaking change.

## The problem in unidiomatic Rust

A published `pub trait` is a promise in both directions. Callers use it, and
*anyone downstream implements it* — which means the day the author wants one
more required method on a trait whose real implementation set was always meant
to be theirs (byte orders, index types, message schemas), every downstream
`impl` breaks and the release is semver-major with no functional change.[^1]
Visibility gives no setting that keeps a trait callable and bound-able by
everyone while implementable only by the author's crate: `pub` is the world,
`pub(crate)` is invisible to it.

The pattern's answer is a combination of two privacy rules: a trait cannot be
implemented without its supertraits, and items in a private module cannot be
named outside it. Chain them and the public trait becomes implementable exactly
where the private module is.

## The Rust rendering

The canonical form, straight from the API guideline:[^1]

```text
   pub trait Alphabet: sealed::Sealed { ... }   public: callable, bound-able
                     │
                     │ supertrait bound — implementing Alphabet requires Sealed
                     ▼
   mod sealed { pub trait Sealed {} }           private module: nameable only
                                                   inside `alphabets`
   impl sealed::Sealed for Dna {}               the crate's own types, here
```

```rust,warn
mod alphabets {
    mod sealed {
        pub trait Sealed {}
    }

    /// This trait is sealed and cannot be implemented for types outside
    /// this crate.
    pub trait Alphabet: sealed::Sealed {
        fn complement(base: u8) -> u8;
    }

    pub struct Dna;
    pub struct Rna;

    impl sealed::Sealed for Dna {}
    impl sealed::Sealed for Rna {}

    impl Alphabet for Dna {
        fn complement(base: u8) -> u8 {
            match base {
                b'A' => b'T',
                b'T' => b'A',
                b'G' => b'C',
                b'C' => b'G',
                other => other,
            }
        }
    }

    impl Alphabet for Rna {
        fn complement(base: u8) -> u8 {
            match base {
                b'A' => b'U',
                b'U' => b'A',
                b'G' => b'C',
                b'C' => b'G',
                other => other,
            }
        }
    }

    pub fn revcomp<A: Alphabet>(seq: &[u8]) -> Vec<u8> {
        seq.iter().rev().map(|b| A::complement(*b)).collect()
    }
}

fn main() {
    assert_eq!(alphabets::revcomp::<alphabets::Dna>(b"AGGT"), b"ACCT");
    assert_eq!(alphabets::revcomp::<alphabets::Rna>(b"AGGU"), b"ACCU");
    println!("the schema set is closed by construction");
}
```

Outside attempt, with the compiler's own vocabulary:

```rust,ignore
mod alphabets {
    mod sealed {
        pub trait Sealed {}
    }

    pub trait Alphabet: sealed::Sealed {
        fn complement(base: u8) -> u8;
    }

    pub struct Dna;

    impl sealed::Sealed for Dna {}

    impl Alphabet for Dna {
        fn complement(base: u8) -> u8 {
            base
        }
    }
}

mod downstream {
    pub struct CodonTable;

    // fails: the trait bound `CodonTable: Sealed` is not satisfied
    impl super::alphabets::Alphabet for CodonTable {
        fn complement(base: u8) -> u8 {
            base
        }
    }
}

fn main() {
    println!("{}", <alphabets::Dna as alphabets::Alphabet>::complement(b'A'));
}
```

Rustc's note goes on to say `Alphabet` "is a 'sealed trait', because to
implement it you also need to implement `alphabets::sealed::Sealed`, which is
not accessible" — the language learned the pattern's name.[^1] Why the rendering
takes this shape: implementation sets are the thing privacy can control
*transitively*; the bound is public but un-implementable elsewhere, so generic
machinery (`revcomp::<A: Alphabet>` above) quantifies over a closed set that
users can still extend *calls* over. The semver accounting, from the guideline:
adding a method to the sealed trait is non-breaking (all impls are in-crate),
methods marked `#[doc(hidden)]` may have their signatures changed, while
removals and signature changes of public methods remain breaking — and the
sealed status "should be documented" so users are not frustrated trying to
implement it.[^1] Williams' ch10 runs the pattern at domain scale:
`MessageSchema: private::Sealed` with `JsonSchema`/`TextSchema` as the only
implementors, feeding a generic `TypedMessage<S>` whose schemas — serialize,
deserialize, validate — are guaranteed to be the crate's own.[^2]

Ecosystem lens: blessed.rs lists no sealed-trait crate (checked 2026-12-30)[^4]
— the seal is module machinery, not a dependency; the guideline's named
exemplars are inside heavyweights users already have: `serde_json::value::Index`
and `byteorder::ByteOrder`.[^1]

`#[non_exhaustive]` is the same weapon for *data*: the Community book's
privacy-for-extensibility page pairs it (on structs, enums, and variants, across
crate boundaries) with the private-`_field: ()` trick inside a crate, so
constructors and match patterns stay the author's to change; it warns the cost
is ergonomics — clients must handle the wildcard case, and bumping a major
version is often the better tool.[^3] Trait or type, the mechanism is one
decision: close the set with privacy, open it only where extension is the point.

## When it earns its keep

- The implementation set is deliberately closed and users are meant to *call*,
  not implement — byte orders, index types, schemas: the guideline's own
  examples.[^1]
- You want semver headroom on a trait that generic machinery is parameterized on
  (`TypedMessage<S: MessageSchema>`): a new required method lands in one commit
  instead of a coordinated ecosystem release.[^1] [^2]
- You will document the seal in rustdoc — the guideline's stated condition,
  since otherwise users discover the wall by frustration.[^1]

## When the language ate it

- You actually wanted invisibility: sealing leaves the trait and all its public
  methods fully visible; hidden things are `pub(crate)`.
  [seal-traits-for-controlled-extension](../../../rust-review/references/idioms/seal-traits-for-controlled-extension.md)
- The extensible set is fields or enum variants, not trait impls:
  `#[non_exhaustive]` (or a private `_field` crate-internally) is the
  built-in.[^3]
- The trait is an extension point — users must plug in their own types: sealing
  turns it into a wall; seal for semver, not hygiene.
  [seal-traits-for-controlled-extension](../../../rust-review/references/idioms/seal-traits-for-controlled-extension.md)
- You expect full future-proofing: removing a method or changing a public
  signature on a sealed trait is still breaking.[^1]

## Related

- [seal-traits-for-controlled-extension](../../../rust-review/references/idioms/seal-traits-for-controlled-extension.md) — the write-time rule: supertrait in
  a private module, and when *not* to seal
- [newtype-in-rust](newtype-in-rust.md) — the same lever on values: private fields close what a
  type means
- [typestate-in-rust](typestate-in-rust.md) — the same privacy chain can close a protocol's marker
  set, so downstream code cannot widen the machine
- [parse-dont-validate-in-rust](parse-dont-validate-in-rust.md) — sealed schemas are parsed-sets: the crate's
  constructor is the only entrance
- [template-method-in-rust](template-method-in-rust.md) — the cautionary sibling: a public trait users
  implement is a contract you can no longer grow for free
- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — the meta-verdict: privacy rules
  cover what "final" and "abstract base" scaffolding was for

## References

[^1]: Rust API Guidelines — `future-proofing.md` §C-SEALED: the
    `pub trait TheTrait: private::Sealed` form with the empty `Sealed` trait in
    a private module; non-breaking method additions and `#[doc(hidden)]`
    signature changes, breaking removals and public signature changes; the
    "document the seal" warning about frustrated users; the
    `serde_json::value::Index` and `byteorder::ByteOrder` examples; the rustc
    "is a 'sealed trait'" diagnostic note is the current compiler's rendering of
    the same mechanism (observed on rustc 1.101):
    <https://rust-lang.github.io/api-guidelines/future-proofing.html#c-sealed>
    (MIT/Apache).

[^2]: Williams. *Design Patterns and Best Practices in Rust*, ch10 —
    `ch10/samsa/src/sealed.rs`: `MessageSchema: private::Sealed` with
    `JsonSchema`/`TextSchema` as the only implementors, feeding
    `TypedMessage<S>` and `MessageHandler<S>`; the seal stated as protecting
    "API stability and type safety" for the closed schema set. Repo (MIT), ideas
    adapted with attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>.

[^3]: rust-unofficial. *Patterns* — "Privacy For Extensibility":
    `#[non_exhaustive]` on structs, enums, and variants across crate boundaries;
    the private-field trick in-crate (with the `_b: ()` zero-cost form); the
    wildcard-arm ergonomics cost and "incrementing the major version ... is
    often a better option" caution:
    <https://github.com/rust-unofficial/patterns/blob/main/src/idioms/priv-extend.md>
    (MPL-2.0, attributed paraphrase).

[^4]: blessed.rs — *Crates for experienced Rust developers*; searched 2026-12-30
    for sealed-trait entries, none present: <https://blessed.rs/crates>.
