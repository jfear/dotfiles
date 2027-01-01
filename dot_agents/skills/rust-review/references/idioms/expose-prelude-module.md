<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/expose-prelude-module.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Expose a `prelude` module re-exporting what every user needs

> TL;DR: collect the imports every user of your crate repeats — core types plus
> extension traits (traits that add methods to other types) — into a
> `pub mod prelude` that contains nothing but `pub use` lines; one
> `use mylib::prelude::*;` replaces the boilerplate and keeps internal module
> paths out of the contract.

## Use when / avoid when

Use when:

- Users of your crate write the same handful of `use` lines to do the common
  thing — core types, error types, and especially extension traits whose methods
  simply do not exist unless the trait is in scope.
- You want module shuffles to stay refactors: users import through the prelude,
  so moving `a::InnerA` to `parsing::lexer::InnerA` edits one `pub use` line
  instead of every downstream file.
- The crate is published and its face should be curated: what the prelude
  re-exports is, in effect, the advertised surface.

Avoid when:

- The crate's surface is one or two items — a prelude is then a whole extra
  module that saves nobody anything, and plain explicit imports serve
  ([no-glob-imports](no-glob-imports.md)).
- Your prelude's names would collide with another prelude users glob alongside
  yours; ambiguity then forces everyone back to explicit paths at the use site.
- Tempted to re-export internals "while we're in there": a prelude is the face,
  not a junk drawer — items reach it deliberately, or stay on their own paths.

## Idiomatic

```rust
// One file stands in for a crate: `mod mylib` is its `lib.rs`, the nested
// `mod prelude` is `src/prelude.rs`. The idiom is the module's contents —
// re-exports only — not where the file lives.
mod mylib {
    pub mod a {
        pub struct InnerA;
    }

    pub mod b {
        pub struct InnerB;
    }

    pub struct TopLevelStruct;

    pub trait Describe {
        fn describe(&self) -> String;
    }

    impl Describe for TopLevelStruct {
        fn describe(&self) -> String {
            String::from("top level")
        }
    }

    // The crate's face: nothing is defined here, everything is re-exported.
    pub mod prelude {
        pub use super::a::InnerA;
        pub use super::b::InnerB;
        pub use super::Describe;
        pub use super::TopLevelStruct;
    }
}

use mylib::prelude::*;

fn main() {
    let top = TopLevelStruct;
    // `describe` resolves only because the prelude brought the trait in scope.
    assert_eq!(top.describe(), "top level");
    let _pair = (InnerA, InnerB);
}
```

## Non-idiomatic

```rust
// The same crate with no prelude: every consumer carries the full hunt, and
// the internal tree becomes the contract.
mod mylib {
    pub mod a {
        pub struct InnerA;
    }

    pub mod b {
        pub struct InnerB;
    }

    pub struct TopLevelStruct;

    pub trait Describe {
        fn describe(&self) -> String;
    }

    impl Describe for TopLevelStruct {
        fn describe(&self) -> String {
            String::from("top level")
        }
    }
}

// What each downstream file must now repeat:
use mylib::a::InnerA;
use mylib::b::InnerB;
use mylib::Describe;
use mylib::TopLevelStruct;

fn main() {
    let top = TopLevelStruct;
    assert_eq!(top.describe(), "top level");
    let _pair = (InnerA, InnerB);
}
```

Worse: four `use` lines per consumer file, each pinning `mylib`'s internal
layout. Rename `mylib::a` to `mylib::parsing` and every consumer breaks even
though `InnerA` itself never changed — the module tree became public contract
purely by being written downstream. The trait import fails invisibly: drop
`use mylib::Describe` and the method call dies with "no method named `describe`
found for struct `TopLevelStruct`" — an error at the call site that never
mentions the missing import. The prelude collapses the repeated boilerplate into
one curated line, makes the internal tree refactorable behind the re-exports,
and puts extension traits where they cannot be forgotten. Glob imports are
normally banned ([no-glob-imports](no-glob-imports.md)); a crate's prelude is the conventional
exception — a glob is recommended exactly when the target is a prelude.

## Related

- [no-glob-imports](no-glob-imports.md) — the rule whose one sanctioned exception a prelude is;
  explicit imports remain fine for users who want them
- [mod-rs-declarations-only](mod-rs-declarations-only.md) — the same discipline one file over: interface
  lines (declarations, re-exports) apart from definitions
- [extend-foreign-types-via-extension-traits](extend-foreign-types-via-extension-traits.md) — the trait kind that makes a
  prelude necessary: methods vanish without the trait in scope

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book>

- idiomatic-rust-book — ch08/mylib/src/lib.rs and ch08/mylib/src/prelude.rs: a
  crate root declaring `pub mod a; pub mod b; pub mod prelude;` beside a
  top-level struct, with `prelude.rs` holding nothing but three `pub use`
  re-exports (`crate::a::InnerA`, `crate::b::InnerB`, `crate::TopLevelStruct`) —
  the pattern's whole mechanism shown as code
