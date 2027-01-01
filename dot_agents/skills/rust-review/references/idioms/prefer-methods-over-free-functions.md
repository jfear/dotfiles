<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/prefer-methods-over-free-functions.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Prefer a method with a receiver over a free function taking the value as first argument

> TL;DR: an operation clearly associated with a type lives in `impl T` behind a
> `self` receiver — no import, no `&` written at the call, discoverable in the
> type's rustdoc; the contested case is a "receiver" that is only a bag of
> arguments ([prefer-free-functions-over-doer-objects](prefer-free-functions-over-doer-objects.md)).

## Use when / avoid when

Use a method when:

- The operation is clearly associated with a particular type: `deck.draw(2)`
  belongs on `Deck`, and a reader browsing rustdoc should find it there —
  api-guidelines' C-METHOD sells methods on the question "what can I do with a
  value of type `T`".
- You want the call site short without imports or qualification: the caller
  needs only a value of the type, and invocation autoborrows — the `.` call
  writes the `&` or `&mut` for you, mutable borrows included.
- Ownership distinctions belong at the call site: `self`, `&self`, `&mut self`
  convey them more clearly than a first argument, and the receiver shows
  mutation in the type the caller already holds
  ([show-mutation-in-self-receiver](show-mutation-in-self-receiver.md)).

Keep a free function when:

- The would-be receiver is just the arguments to one action, created only to
  execute it — rust-analyzer's "doer" objects, where the guide prefers
  `do_thing(arg1, arg2)` over `ThingDoer::new(arg1, arg2).do()`
  ([prefer-free-functions-over-doer-objects](prefer-free-functions-over-doer-objects.md)).
- The type is foreign and you are adding capability to it: the answer is still
  method-shaped, via an extension trait rather than a free function
  ([extend-foreign-types-via-extension-traits](extend-foreign-types-via-extension-traits.md)).
- No value is primary: conversions and symmetric multi-type operations
  (`mem::swap`) have no natural receiver to attach to.

## Idiomatic

```rust
struct Deck {
    cards: Vec<u32>,
}

impl Deck {
    fn draw(&mut self, count: usize) -> usize {
        let drawn = count.min(self.cards.len());
        self.cards.truncate(self.cards.len() - drawn);
        drawn
    }
}

fn main() {
    let mut deck = Deck {
        cards: vec![1, 2, 3, 4, 5],
    };
    // No function to import, no written `&mut`: the receiver autoborrows.
    let drawn = deck.draw(2);
    assert_eq!((drawn, deck.cards.len()), (2, 3));
}
```

## Non-idiomatic

```rust
struct Deck {
    cards: Vec<u32>,
}

// Same operation; the "receiver" is an ordinary first argument.
fn draw(deck: &mut Deck, count: usize) -> usize {
    let drawn = count.min(deck.cards.len());
    deck.cards.truncate(deck.cards.len() - drawn);
    drawn
}

fn main() {
    let mut deck = Deck {
        cards: vec![1, 2, 3, 4, 5],
    };
    let drawn = draw(&mut deck, 2);
    assert_eq!((drawn, deck.cards.len()), (2, 3));
}
```

Worse: behavior identical, ergonomics gone — exactly C-METHOD's complaint. The
free function must be imported or path-qualified to be used at all, the caller
writes `&mut deck` by hand where a receiver autoborrows, and `Deck`'s rustdoc
page no longer answers what you can do with a `Deck`. The `deck: &mut Deck`
first argument states the ownership contract, but in a position the eye reads as
"some parameter" rather than "this value is being acted on and changed". The
operation and the type evolve together and live apart; nothing binds them.

The other camp, fairly stated: rust-analyzer's style guide opposes a different
shape — "doer" objects, "objects which are created only to execute a single
action", `ThingDoer::new(arg1, arg2).do()` where `do_thing(arg1, arg2)` would
do. Its rationale is outward-API hygiene: "not bothering the caller with
irrelevant details, not mixing user API with implementor API". The two rules
touch only when the receiver is incidental — a struct that holds no state beyond
the arguments of one call. There, C-METHOD's discoverability and autoborrow
gains evaporate (the value dies at the call) while the doer's cost (two names
and a construction dance) stays; where a real receiver outlives the call,
rust-analyzer keeps its context structs behind the free function rather than
arguing against methods. The dispute is over where a receiver is *clear*, not
over the mechanics of `.` — and both camps land on methods for ordinary stateful
types ([prefer-free-functions-over-doer-objects](prefer-free-functions-over-doer-objects.md)).

## Related

- [prefer-free-functions-over-doer-objects](prefer-free-functions-over-doer-objects.md) — the other side of the same
  dispute: when the "receiver" is only a bag of arguments, free function wins
- [show-mutation-in-self-receiver](show-mutation-in-self-receiver.md) — the receiver's payoff once the operation
  is a method: the signature advertises state change
- [extend-foreign-types-via-extension-traits](extend-foreign-types-via-extension-traits.md) — for foreign types the answer
  stays method-shaped, just via a trait
- [smart-pointers-no-shadowed-inherent-methods](smart-pointers-no-shadowed-inherent-methods.md) — the one place api-guidelines
  itself retreats from an inherent method: a `Deref`-shadowing name, resolved by
  `Box::into_raw`-style associated functions

## Sources

Upstream: <https://github.com/rust-lang/api-guidelines> ,
<https://github.com/rust-lang/rust-analyzer>

- api-guidelines — src/predictability.md (C-METHOD): "Functions with a clear
  receiver are methods"; prefer `impl Foo { pub fn frob(&self, w: widget) }`
  over `pub fn frob(foo: &Foo, w: widget)` "for any operation that is clearly
  associated with a particular type"; advantages — no import or qualification
  needed, autoborrowing including mutable borrows, rustdoc answers "what can I
  do with a value of type `T`", `self` notation conveys ownership distinctions
- rust-analyzer — docs/book/src/contributing/style.md, "Functions Over Objects"
  (counter-position): avoid creating "doer" objects, "objects which are created
  only to execute a single action"; `do_thing(arg1, arg2)` GOOD vs
  `ThingDoer::new(arg1, arg2).do()` BAD; the rule "concerns only outward API" —
  an internal `Ctx` with a `run` method is endorsed
