<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/seal-traits-for-controlled-extension.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Seal public traits when implementations must not come from downstream

> TL;DR: Require a supertrait (another trait your trait is bounded by) living in
> a private module (`pub trait TheTrait: private::Sealed`) so only your crate
> can implement the trait — then adding methods to it stays a non-breaking
> change.

## Use when / avoid when

Seal the trait when:

- The set of implementations is deliberately closed — byte orders, index types,
  message schemas — and users are meant to *call* the trait's methods, never
  implement them (api-guidelines' examples: `serde_json::value::Index`,
  `byteorder::ByteOrder`).
- You want semver headroom: a new *required* method on an unsealed public trait
  breaks every downstream impl; sealed, the impls are all in your crate and a
  trait change lands in one commit.
- Generic machinery is parameterized on the trait — the Design Patterns and Best
  Practices in Rust book's `TypedMessage<S: MessageSchema>` — and the set of
  valid `S` is yours to control.
- You publish the trait, but are willing to document in rustdoc that it is
  sealed and not implementable outside the crate — the guideline warns of
  "frustrated users trying to implement the trait" otherwise.

Don't seal when:

- The trait is an extension point and users must be able to plug in their own
  types (`From`, `Iterator`, serde's own `Serialize`): sealing is a semver tool,
  not hygiene, and it turns your trait into a wall.
- You actually want *invisibility*: sealing does not hide the trait — it stays
  `pub` and every public method stays callable; only implementability is
  restricted. For hidden things use `pub(crate)`.
- You expect full future-proofing: removing a public method or changing the
  signature of a public method on a sealed trait is still a breaking change.
  Sealing closes the implementor set, nothing more.

## Idiomatic

```rust
mod private {
    // Cannot be named outside this crate, so no downstream `impl` can ever
    // satisfy the supertrait bound.
    pub trait Sealed {}
}

/// This trait is sealed and cannot be implemented for types outside this
/// crate.
pub trait Schema: private::Sealed {
    fn encode(text: &str) -> Vec<u8>;
    fn id() -> &'static str;
}

pub struct TextSchema;

impl private::Sealed for TextSchema {}

impl Schema for TextSchema {
    fn encode(text: &str) -> Vec<u8> {
        text.as_bytes().to_vec()
    }

    fn id() -> &'static str {
        "text_v1"
    }
}

pub struct LenPrefixSchema;

impl private::Sealed for LenPrefixSchema {}

impl Schema for LenPrefixSchema {
    fn encode(text: &str) -> Vec<u8> {
        let mut out = vec![text.len() as u8];
        out.extend_from_slice(text.as_bytes());
        out
    }

    fn id() -> &'static str {
        "len_v1"
    }
}

fn handle<S: Schema>(text: &str) -> Vec<u8> {
    S::encode(text)
}

fn main() {
    assert_eq!(handle::<TextSchema>("hi"), b"hi");
    assert_eq!(handle::<LenPrefixSchema>("hi"), vec![2, b'h', b'i']);
    println!("{} then {}", TextSchema::id(), LenPrefixSchema::id());
}
```

## Non-idiomatic

```rust,ignore
// fails: not all trait items implemented, missing: `id`
pub trait Schema {
    fn encode(text: &str) -> Vec<u8>;

    // Added in v0.2 with no sensible default: every impl outside this crate
    // is now a compile error.
    fn id() -> &'static str;
}

// A user's impl, written against v0.1, before `id` existed.
pub struct TextSchema;

impl Schema for TextSchema {
    fn encode(text: &str) -> Vec<u8> {
        text.as_bytes().to_vec()
    }
}

fn main() {
    println!("{}", TextSchema::encode("hi").len());
}
```

Worse: an unsealed public trait hands every future trait edit to your users. A
new required method — one with no default that would be an honest lie — produces
E0046 in every downstream `impl`, forcing user code to change for a release that
only added capability; the usual outcome is either a shipped default that lies
or a feature you dare not add. The sealed version is the same v0.2 diff with the
user's file deleted from the blast radius: all implementations live in your
crate, so the method addition is a non-breaking-change release, and
`#[doc(hidden)]` methods (public but omitted from rustdoc, hence not part of the
documented API) are free to change signature too. The cost is the point — you
traded away user extension, so make that trade deliberately and document it.

## Related

- [declare-supertrait-bounds](declare-supertrait-bounds.md) — the seal is a supertrait bound on a trait
  downstream cannot even name
- [grant-capabilities-with-blanket-impls](grant-capabilities-with-blanket-impls.md) — the opposite move: open the trait
  to every type meeting its bounds
- [extend-foreign-types-via-extension-traits](extend-foreign-types-via-extension-traits.md) — what sealed-trait users do
  instead: define their own extension trait
- [mark-public-types-non-exhaustive](mark-public-types-non-exhaustive.md) — the same future-proofing instinct on
  the value and variant space instead of implementations

## Sources

Upstream: <https://github.com/rust-lang/api-guidelines> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- api-guidelines — src/future-proofing.md: C-SEALED —
  `pub trait TheTrait: private::Sealed` with the empty `Sealed` trait in a
  private module, which "cannot be named by downstream crates"; non-breaking
  method additions and `#[doc(hidden)]` signature changes become legal, removals
  and public signature changes remain breaking; document the seal; examples
  `serde_json::value::Index` and `byteorder::ByteOrder`
- Design-Patterns-and-Best-Practices-in-Rust — ch10/samsa/src/sealed.rs:
  `MessageSchema: private::Sealed` with in-crate `JsonSchema`/`TextSchema` as
  the only implementors, feeding the generic `TypedMessage<S>` and
  `MessageHandler<S>`; the seal guarantees "API stability and type safety" for
  the closed schema set (that source uses serde_json for its payloads; the
  snippet above is the same mechanism, std-only)
