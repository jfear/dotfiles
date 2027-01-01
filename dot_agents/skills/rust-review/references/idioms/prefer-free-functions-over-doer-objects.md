<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/prefer-free-functions-over-doer-objects.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Avoid "doer" objects; keep behavior in free functions, structs only for state

> TL;DR: an object constructed only to execute one action leaks the
> implementation's staging into the public API — expose a free function and keep
> the context struct private; when state outlives the call, a method is the
> right shape ([prefer-methods-over-free-functions](prefer-methods-over-free-functions.md)).

## Use when / avoid when

Keep a free function when:

- Callers would construct an object only to call one thing and drop it:
  `ThingDoer::new(arg1, arg2).do()` makes the user-facing API the implementor's
  staging, and rust-analyzer's rule is exactly "avoid creating doer objects".
- The behavior genuinely wants a context object while it runs: the endorsed
  shape is a public free `do_thing` that builds a private `Ctx` and calls
  `ctx.run()` — the struct stays an implementation detail.
- A type name is still wanted for domain reasons: the middle ground
  rust-analyzer permits is one associated function, `ThingDoer::do(arg1, arg2)`,
  which hides the construct-then-run dance behind a single call.

Give the behavior a receiver when:

- The object holds real state across calls or beyond them — then the receiver is
  not incidental and api-guidelines' C-METHOD applies
  ([prefer-methods-over-free-functions](prefer-methods-over-free-functions.md)).
- Construction is validated, expensive, or reused for several operations: that
  is an object, not a doer; a builder accumulating options across setter calls
  is state, not staging ([use-builder-for-complex-construction](use-builder-for-complex-construction.md)).
- The bundle of arguments is itself meaningful data: a plain `Config` struct is
  the sanctioned argument bundle, with no behavior attached
  ([config-struct-over-many-params](config-struct-over-many-params.md)).

## Idiomatic

```rust,run
// Outward API: one free function.
pub fn count_long_words(words: &[String], min_len: usize) -> usize {
    let ctx = Ctx { min_len };
    ctx.run(words)
}

// Implementation detail: a context struct behind the boundary is fine.
struct Ctx {
    min_len: usize,
}

impl Ctx {
    fn run(self, words: &[String]) -> usize {
        words
            .iter()
            .filter(|word| word.len() >= self.min_len)
            .count()
    }
}

fn main() {
    let words: Vec<String> = ["alpha", "be", "gamma", "dd"]
        .iter()
        .map(|word| word.to_string())
        .collect();
    assert_eq!(count_long_words(&words, 4), 2);
    println!("one free function outward, context struct hidden");
}
```

## Non-idiomatic

```rust
pub struct WordDoer {
    words: Vec<String>,
    min_len: usize,
}

impl WordDoer {
    pub fn new(words: Vec<String>, min_len: usize) -> Self {
        Self { words, min_len }
    }

    pub fn do_thing(self) -> usize {
        self.words
            .iter()
            .filter(|word| word.len() >= self.min_len)
            .count()
    }
}

fn main() {
    let words: Vec<String> = ["alpha", "be", "gamma", "dd"]
        .iter()
        .map(|word| word.to_string())
        .collect();
    // The caller learns two names and a dance to compute one number.
    assert_eq!(WordDoer::new(words, 4).do_thing(), 2);
}
```

Worse: same answer, more surface. To compute one number the caller must meet
`WordDoer`, `WordDoer::new`, and `do_thing`, and supply the arguments in the
order a constructor demands — three API items where
`count_long_words(&words, 4)` is one. Nothing in the struct outlives the call:
`words` and `min_len` are exactly the arguments, so the object exists only to
stage the action, which is rust-analyzer's definition of a doer and the reason
it is marked BAD against `ThingDoer::new(arg1, arg2).do()`. The rationale is
stated as "not bothering the caller with irrelevant details, not mixing user API
with implementor API": the private `Ctx` in the idiomatic block is the same
staging, kept where the caller never has to see it.

The other camp, fairly stated: api-guidelines' C-METHOD would rather everything
with a clear receiver be a method — "for any operation that is clearly
associated with a particular type", citing no-import use, autoborrowing, rustdoc
discoverability, and `self` notation. Read against this rule, the two address
different objects: C-METHOD assumes a type whose values exist independently of
the operation, while a doer's only purpose is the operation. Where they
genuinely meet, rust-analyzer already concedes a compromise — the associated
function `ThingDoer::do(arg1, arg2)` keeps the type name in the path (a nod to
discoverability) while deleting the construction dance — and C-METHOD never asks
you to invent a type just to hang a function on it. The tie-break both camps
accept: does the struct's state outlive the call? Yes — method; no — function
([prefer-methods-over-free-functions](prefer-methods-over-free-functions.md)).

## Related

- [prefer-methods-over-free-functions](prefer-methods-over-free-functions.md) — the other side of the same dispute:
  with a real receiver, api-guidelines wants a method
- [show-mutation-in-self-receiver](show-mutation-in-self-receiver.md) — the receiver earns its place by
  advertising state change; a doer has no state to advertise
- [use-builder-for-complex-construction](use-builder-for-complex-construction.md) — the object that is not a doer: a
  builder accumulates state across many calls before one `build`
- [config-struct-over-many-params](config-struct-over-many-params.md) — when arguments need a struct, make it
  data, not a behavior object

## Sources

Upstream: <https://github.com/rust-lang/rust-analyzer> ,
<https://github.com/rust-lang/api-guidelines>

- rust-analyzer — docs/book/src/contributing/style.md, "Functions Over Objects":
  avoid "doer" objects, "objects which are created only to execute a single
  action"; `do_thing(arg1, arg2)` GOOD vs `ThingDoer::new(arg1, arg2).do()` BAD;
  rule "concerns only outward API" — a private `Ctx` with `run` inside
  `do_thing` is useful, "the difference is that `Ctx` is an impl detail here";
  the acceptable middle ground `ThingDoer::do(arg1, arg2)`; rationale — not
  bothering the caller with irrelevant details, not mixing user API with
  implementor API
- api-guidelines — src/predictability.md (C-METHOD, counter-position): functions
  with a clear receiver are methods, preferred "for any operation that is
  clearly associated with a particular type"; advantages — no import or
  qualification, autoborrowing, rustdoc discoverability, `self` notation
