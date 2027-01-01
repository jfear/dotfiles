<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/hide-generic-params-where-possible.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Hide generic type parameters with elision and `impl Trait` — but keep lifetimes visible

> TL;DR: a type parameter used exactly once in the signature should be
> `impl Trait`; a lifetime parameter with no job should be `'_` — but never drop
> the lifetime argument itself: `Message<'_>` says "this borrows", bare
> `Message` pretends it does not.

## Use when / avoid when

Hide when:

- A function declares a generic type parameter that appears exactly once in the
  signature and ties no two positions together —
  `fn transmit(tx: impl Transmitter, ...)` says all that `<T: Transmitter>`
  says, with one fewer name in the signature and one fewer knob in the API.
- A generic *lifetime* parameter can be elided: write `'_`.
- Writing an `impl` block header: introduce only strictly-necessary constraints
  — every extra bound is cognitive overhead and one scenario the block can no
  longer serve.

Keep visible when:

- Any borrowing type appears in a signature: always `Message<'_>`, never bare
  `Message` — "a type without lifetime parameters looks completely
  self-contained and hence as though may be freely passed around", and that
  appearance is the lie the rule forbids.
- One parameter must tie two positions to the same type
  (`fn merge(a: &mut Vec<T>, b: &[T])`) — naming is what relates them; two
  `impl Trait` positions would let callers pass different types.
- The parameter is the API on purpose: a deliberately general interface
  ([generics-minimize-parameter-assumptions](generics-minimize-parameter-assumptions.md)) or a crate boundary where the
  choice is generics versus `dyn`
  ([avoid-monomorphization-at-crate-boundaries](avoid-monomorphization-at-crate-boundaries.md)).

## Idiomatic

```rust
struct Message<'a>(&'a str);

trait Transmitter {
    fn send(&self, bytes: usize) -> usize;
}

struct Echo;

impl Transmitter for Echo {
    fn send(&self, bytes: usize) -> usize {
        bytes
    }
}

fn transmit(tx: impl Transmitter, message: &Message<'_>) -> usize {
    tx.send(message.0.len())
}

fn main() {
    let text = String::from("hello");
    let message = Message(&text);
    assert_eq!(transmit(Echo, &message), 5);
}
```

## Non-idiomatic

```rust
struct Message<'a>(&'a str);

trait Transmitter {
    fn send(&self, bytes: usize) -> usize;
}

struct Echo;

impl Transmitter for Echo {
    fn send(&self, bytes: usize) -> usize {
        bytes
    }
}

// A named type parameter used once, and a named lifetime with nothing to name.
fn transmit<'a, T: Transmitter>(tx: T, message: &Message<'a>) -> usize {
    tx.send(message.0.len())
}

// Worse: the lifetime argument vanishes, so `Message` reads like a value
// that may be stored and passed anywhere.
fn peek(message: Message) -> usize {
    message.0.len()
}

fn main() {
    let text = String::from("hello");
    assert_eq!(transmit(Echo, &Message(&text)), 5);
    assert_eq!(peek(Message(&text)), 5);
}
```

Worse: nothing is unsound — the elided and spelled-out forms compile to
identical types and semantics — the loss is pure communication, and it is
charged to the next reader. "Generic type parameters add complication to an
API": `<T: Transmitter>` used once is a symbol to open, resolve, and hold for
nothing, and a named `'a` that only decorates one argument advertises a
relationship between inputs and output that does not exist. `peek` is where the
rule earns its keep: `Message` compiles to exactly `Message<'_>`, but it *reads*
like `String` — a caller stores the value, and the borrow error surfaces far
from the signature that hid the borrow. Machine help does not carry this rule:
`clippy::needless_lifetimes` catches only some elidable named lifetimes, the
lint that would forbid the bare `Message` spelling — `elided_lifetimes_in_paths`
— is allow-by-default and must be opted into crate-wide, and nothing ever offers
you the `impl Trait` sugar.

## Related

- [hide-return-representation-behind-newtype-or-impl-trait](hide-return-representation-behind-newtype-or-impl-trait.md) — the
  return-position twin, where `impl Trait` can hide *too much* (type identity)
  and a newtype is the alternative
- [avoid-monomorphization-at-crate-boundaries](avoid-monomorphization-at-crate-boundaries.md) — the stricter sibling at crate
  edges: there, avoid having the parameter at all rather than hiding it
- [generics-minimize-parameter-assumptions](generics-minimize-parameter-assumptions.md) — the opposite pull: when the
  parameter stays, bound it minimally; both rules fight over the same parameter
  from opposite ends
- [model-trait-outputs-as-associated-types](model-trait-outputs-as-associated-types.md) — before parameterising a trait's
  output, check the output is not determined per implementor

## Sources

Upstream: <https://github.com/canonical/rust-best-practices>

- rust-best-practices — site/src/function-discipline.md, "Hide generic type
  parameters": "generic type parameters add complication to an API. Where
  possible, hide generic parameters either through elision, syntactic sugar
  (`impl Trait`) or by leaving them unbound"; on `impl` blocks introduce only
  strictly-necessary constraints (less cognitive overhead, more applicable
  scenarios); on functions, elide a generic lifetime with `'_`, and a generic
  type parameter used once and not too complicated becomes `impl Trait`; GOOD
  `fn transmit(tx: impl Transmitter, message: &Message<'_>)` vs BAD
  `fn transmit<'a, T: Transmitter>(tx: T, message: &Message<'a>)`; "although it
  is possible to omit the unnamed lifetime... this should never be done. A type
  without lifetime parameters looks completely self-contained and hence as
  though may be freely passed around. If a lifetime is present, *always*
  communicate that fact"
