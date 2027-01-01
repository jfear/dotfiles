<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/keep-struct-fields-private-unless-data-only.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Keep struct fields private behind an invariant; make them public only for data-transfer structs

> TL;DR: A public field pins your representation and lets clients break any
> invariant; if the type guarantees anything about a field, keep it private with
> a validating constructor and a borrowed getter — if the struct is passive
> data, drop the accessors entirely.

## Use when / avoid when

Public fields are right when:

- The struct is passive data shuttled between components — api-guidelines'
  "`struct` types in the C spirit: compound, passive data structures" — e.g. a
  `FooConfig` handed to `fn foo`. rust-best-practices adds: if there is a
  reasonable `Default`, prefer all-public fields to cut boilerplate and mark the
  struct `#[non_exhaustive]` to absorb future fields; if not, use a builder.
- You are inside a private API: rust-analyzer's rationale is "we don't provide
  public API, it's cheaper to refactor than to pay getters rent".

Private fields are required when:

- There is an invariant: document it, enforce it in the constructor, keep the
  field private, expose a getter — a public field "prevents the type from
  providing any validation or maintaining any invariants on the contents of the
  field, since clients can mutate it arbitrarily".
- The representation may change: making a field public "pins down a
  representation choice", so renaming, re-typing, or computing it becomes a
  breaking change.
- The no-setters debate, honestly: api-guidelines prescribes "getter/setter
  methods" for hidden fields, while rust-analyzer is blunt — "Never provide
  setters." A setter that does not re-enforce the invariant undoes the privacy
  that motivated hiding the field; a setter that does re-enforce it is an
  intent-named method, not a field-shaped setter (`rename`, not
  `set_first_name`). Where an invariant exists, expose intent or reconstruction;
  where none exists, the debate dissolves — make the field public.

## Idiomatic

```rust
#[derive(Debug)]
pub struct Person {
    // Invariant: `first_name` is never empty.
    first_name: String,
}

impl Person {
    pub fn new(first_name: String) -> Option<Self> {
        if first_name.trim().is_empty() {
            return None;
        }
        Some(Self { first_name })
    }

    // Getters return borrowed data; `-> String` would clone and
    // `-> &String` would disclose representation.
    pub fn first_name(&self) -> &str {
        &self.first_name
    }
}

/// Passive data created by the caller: public fields, no constructor.
#[non_exhaustive]
#[derive(Debug, Default)]
pub struct ExportOptions {
    pub pretty: bool,
    pub line_limit: usize,
}

fn main() {
    let ada = Person::new("Ada".to_string()).expect("non-empty");
    assert_eq!(ada.first_name(), "Ada");
    assert!(Person::new("   ".to_string()).is_none());

    let options = ExportOptions {
        pretty: true,
        ..Default::default()
    };
    assert_eq!(options.line_limit, 0);
    println!("{ada:?} {options:?}");
}
```

## Non-idiomatic

```rust
pub struct Person {
    // Documented invariant: `first_name` is never empty.
    pub first_name: String,
}

impl Person {
    pub fn new(first_name: String) -> Option<Self> {
        if first_name.trim().is_empty() {
            return None;
        }
        Some(Self { first_name })
    }

    pub fn greet(&self) -> String {
        format!("Hello, {}!", self.first_name)
    }
}

fn main() {
    let mut ada = Person::new("Ada".to_string()).expect("non-empty");
    ada.first_name.clear();
    // The constructor's promise is dead; every reader must re-check.
    assert_eq!(ada.greet(), "Hello, !");
    println!("{}", ada.greet());
}
```

Worse — legal, but the invariant is theatre. The field is public, so the
constructor's `trim` check is a promise nobody is bound to keep: one `.clear()`
from any client makes the documented invariant false, `greet` happily emits
`"Hello, !"`, and every method that trusts the field must re-validate
defensively or rot. The second tax is evolution: the public field *is* the
representation, so renaming it, changing its type, or deriving it from other
fields breaks every client — rust-best-practices' list of what all-public-field
"object" structs forfeit (nice call chains, implicit parameter conversions,
computed fields) ends with exactly this: "if it is later decided that any of
these properties is beneficial, we face either a breaking change to fix it or
extra complication to work around it." The splitting question is always the same
one: can the field hold any value without breaking something? Yes — public data
struct; no — private field, enforced constructor, borrowed getter.

## Related

- [validate-newtypes-at-construction](validate-newtypes-at-construction.md) — the same invariant discipline where
  there is exactly one field to hide
- [config-struct-over-many-params](config-struct-over-many-params.md) — the data-transfer config struct whose
  public fields this rule endorses
- [mark-public-types-non-exhaustive](mark-public-types-non-exhaustive.md) — what lets a public-field struct absorb
  new fields as a non-breaking change, at the cost of downstream struct literals
- [use-builder-for-complex-construction](use-builder-for-complex-construction.md) — the construction path when an
  invariant-bearing struct outgrows plain constructors
- [implement-default-for-composeable-types](implement-default-for-composeable-types.md) — `..Default::default()` above:
  public fields plus `Default` are the composing pair

## Sources

Upstream: <https://github.com/rust-lang/api-guidelines> ,
<https://github.com/canonical/rust-best-practices> ,
<https://github.com/rust-lang/rust-analyzer>

- api-guidelines — src/future-proofing.md: C-STRUCT-PRIVATE — public fields "pin
  down a representation choice" and prevent validation/invariants since clients
  mutate arbitrarily; public fields most appropriate for passive C-spirit
  structs, otherwise getter/setter methods (the setter half of the debate)
- rust-best-practices — site/src/code-discipline.md: "Constructors vs. structs
  with all fields public" — constructor or builder for model-object structs
  (call-chain formatting, implicit conversions, computed fields); all-public
  fields plus `#[non_exhaustive]` for data-transfer structs with a reasonable
  `Default`, builder otherwise
- rust-analyzer — docs/book/src/contributing/style.md, "Getters & Setters"
  (counter-position on setters): field public iff no invariant, else
  document/enforce-privatize/get; "Never provide setters"; getters return
  borrowed data — `&str` over `String`, `Option<&str>` over `&Option<String>`
