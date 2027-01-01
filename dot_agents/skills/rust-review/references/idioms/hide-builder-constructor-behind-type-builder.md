<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/hide-builder-constructor-behind-type-builder.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Expose construction as `MyType::builder()`, not a public `MyTypeBuilder::new()`

> TL;DR: the builder is an implementation detail of construction: give `MyType`
> a `builder()` associated function, keep the builder's constructor non-public,
> and users learn exactly one entry point.

## Use when / avoid when

Use `MyType::builder()` when:

- You ship a type whose construction runs through a builder across a module or
  crate boundary: rust-best-practices' Builder visibility rule — "The type
  `MyTypeBuilder` should not have a public constructor. In typical usage, users
  of `MyType` shouldn't need to import `MyTypeBuilder`, it should be a seamless
  part of `MyType`."
- You are naming the construction API at all: the same guide's Builder naming
  rule fixes the shape — a builder for `MyType` is reached by the associated
  function `builder()` returning `MyTypeBuilder`, with a fallible `.build()`
  producing `MyType`, so typical usage is `Foo::builder().bar(bar).build()?`.
- The builder's fields or type may change: call sites written against
  `Report::builder()` survive renaming or reworking of the builder type; call
  sites that import `ReportBuilder` do not.

Skip the indirection when:

- The builder has earned a name of its own as a domain concept — std's
  `Command`-style builder that is itself the API;
  [use-builder-for-complex-construction](use-builder-for-complex-construction.md) carries that case, where no
  `::builder()` wrapper exists because the builder is what users mean.
- Builder and user sit in one private module: there is no discovery problem to
  solve, and `builder()` would be ceremony.

## Idiomatic

```rust
#[derive(Debug, PartialEq)]
struct Report {
    title: String,
    copies: u32,
}

struct ReportBuilder {
    title: String,
    copies: u32,
}

impl Report {
    // The only way in: construction is a seamless part of `Report`.
    fn builder() -> ReportBuilder {
        ReportBuilder::new()
    }
}

impl ReportBuilder {
    // No `pub`: outside this module, `Report::builder()` is the sole entry.
    fn new() -> Self {
        Self {
            title: String::new(),
            copies: 1,
        }
    }

    fn title(self, title: &str) -> Self {
        Self {
            title: title.into(),
            ..self
        }
    }

    fn copies(self, copies: u32) -> Self {
        Self { copies, ..self }
    }

    // Fallible, per the naming rule: required parts are checked here.
    fn build(self) -> Result<Report, String> {
        if self.title.is_empty() {
            return Err(String::from("title is required"));
        }
        Ok(Report {
            title: self.title,
            copies: self.copies,
        })
    }
}

fn main() -> Result<(), String> {
    let report = Report::builder().title("wave 3").copies(2).build()?;
    assert_eq!(report.title, "wave 3");
    assert_eq!(report.copies, 2);
    assert!(Report::builder().build().is_err());
    Ok(())
}
```

## Non-idiomatic

```rust
mod reports {
    #[derive(Debug, PartialEq)]
    pub struct Report {
        pub title: String,
        pub copies: u32,
    }

    pub struct ReportBuilder {
        title: String,
        copies: u32,
    }

    impl ReportBuilder {
        // The smell: a second public constructor for building a `Report`.
        pub fn new() -> Self {
            Self {
                title: String::new(),
                copies: 1,
            }
        }

        pub fn title(self, title: &str) -> Self {
            Self {
                title: title.into(),
                ..self
            }
        }

        pub fn build(self) -> Result<Report, String> {
            if self.title.is_empty() {
                return Err(String::from("title is required"));
            }
            Ok(Report {
                title: self.title,
                copies: self.copies,
            })
        }
    }
}

use reports::{Report, ReportBuilder};

fn main() -> Result<(), String> {
    // The import list is the complaint: callers must know both names exist.
    let report: Report = ReportBuilder::new().title("wave 3").build()?;
    assert_eq!(report.title, "wave 3");
    assert_eq!(report.copies, 1);
    Ok(())
}
```

The avoid-shape is verbatim what rust-best-practices marks ⚠️:
`use some_crate::{Foo, FooBuilder}; let foo = FooBuilder::new()...`. It
compiles, but the crate now exports two nouns per constructible type and the
relationship between them is folklore: documentation must explain which entry
point is canonical, renaming the builder type becomes a breaking change to
downstream imports, and nothing stops the same crate also shipping
`Report::new(..)` beside `ReportBuilder::new(..)` with subtly different
defaults. In a single-file snippet the visibility trick is invisible to the eye
— the load-bearing detail is that `fn new` above has no `pub`: in a real crate
only `Report::builder()` is exported, and users cannot bypass it because they
cannot even name the builder's construction.

## Related

- [use-builder-for-complex-construction](use-builder-for-complex-construction.md) — why the builder exists at all,
  including the `Command` exception where the builder is the named API
- [builder-setters-consume-self](builder-setters-consume-self.md) — the receiver shape of the setters hanging
  off the builder you just hid
- [model-optional-arguments-with-builders-or-options](model-optional-arguments-with-builders-or-options.md) — the optional-argument
  dispute this builder is the mainstream answer to
- [provide-new-associated-constructors](provide-new-associated-constructors.md) — same discovery principle for
  construction that needs no builder
- [expose-prelude-module](expose-prelude-module.md) — the same seam one level up: curate what users must
  import, keep implementation items unnamed

## Sources

Upstream: <https://github.com/canonical/rust-best-practices>

- rust-best-practices — src/function-discipline.md, "Builder visibility":
  `MyTypeBuilder` should not have a public constructor and should not need
  importing; ✅ `let foo = Foo::builder().foo("foo").bar("bar").build()?;` vs ⚠️
  `use some_crate::{Foo, FooBuilder}; let foo = FooBuilder::new()...`
- rust-best-practices — src/naming-discipline.md, "Builder naming": a builder
  for `MyType` is provided as associated function `builder()` returning
  `MyTypeBuilder`, which "must also have a fallible `.build()` method, which
  returns a `MyType`"; typical usage `Foo::builder().bar(bar).build()?`
