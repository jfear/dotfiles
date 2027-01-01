<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/use-cow-to-clone-only-on-write.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Use `Cow` to clone only when a write actually happens

> TL;DR: when a function may or may not modify its input, take and return
> `Cow<'_, T>`: reads borrow the original for free, and the first `to_mut()` is
> the one and only clone.

## Use when / avoid when

Use `Cow` when:

- A transform usually returns its input unchanged — normalize, sanitize,
  case-fold, replace-if-present — and returning `String`/`Vec` would allocate on
  every unchanged call.
- A struct field is usually the default/borrowed data but occasionally gets
  appended to: `Cow<'a, [T]>` or `Cow<'a, str>` delays the allocation until the
  append that needs it.
- Deserializing or parsing where most values fit the borrowed form verbatim and
  only escaped/owned ones need a heap copy.

Avoid when:

- The value is *always* modified — then take the owned type directly; a `Cow`
  whose `to_mut()` fires unconditionally is ceremony over the same clone.
- The value is never modified — `&str`/`&[T]` says so more cheaply and more
  honestly.
- The payload is tiny — `Cow` is an enum (tag + pointer/owned), so for
  `i32`-sized data just pass the value.

## Idiomatic

```rust,run
use std::borrow::Cow;

/// The classic Cow job: shout only cows that need it.
fn shout(mut cow: Cow<'_, str>) -> Cow<'_, str> {
    if cow.contains("moo") {
        // to_mut() is the clone point: Borrowed -> Owned happens right here.
        let loud = cow.to_mut().replace("moo", "MOO");
        assert!(matches!(cow, Cow::Owned(_)));
        Cow::Owned(loud)
    } else {
        cow // unchanged path: still Borrowed, zero allocations
    }
}

fn main() {
    // A value that will not change: borrow it, never copy it.
    let quiet: Cow<'_, str> = Cow::from("the cow says neigh");
    assert!(matches!(quiet, Cow::Borrowed(_)));
    let passed_through = shout(quiet.clone());
    assert!(matches!(passed_through, Cow::Borrowed(_)));
    assert_eq!(passed_through, "the cow says neigh");

    // A value that will change: one clone, at to_mut().
    let loud: Cow<'_, str> = Cow::from("the cow says moo");
    assert!(matches!(loud, Cow::Borrowed(_)));
    let yelled = shout(loud.clone());
    assert!(matches!(yelled, Cow::Owned(_)));
    assert_eq!(yelled, "the cow says MOO");
    // the original was never touched by the mutating path
    assert_eq!(loud, "the cow says moo");
    assert!(matches!(loud, Cow::Borrowed(_)));

    // to_mut() clones at most once per Cow, not once per call:
    let mut once: Cow<'_, [i32]> = Cow::from(&[1, 2, 3][..]);
    let first = once.to_mut() as *mut Vec<i32>;
    let second = once.to_mut() as *mut Vec<i32>;
    assert_eq!(first, second);
    println!("clone fired only on the write path");
}
```

`Cow<'a, B>` ("clone-on-write") is either `Borrowed(&B)` or `Owned(B::Owned)`;
pattern-matching reports which (the old `is_owned()` method is gone from stable
rustc, and its intended replacement `Cow::is_borrowed` is still unstable). The
state transition shown above — `Borrowed` before the call, `Owned` only in the
branch that writes — is what `to_mut()` does: the first call performs the
deferred clone and returns `&mut` to the now-owned value; later `to_mut()` calls
reuse it (the pointer equality above), so the cost is one clone per `Cow`, not
per access. The book's example is exactly this decision shape: `loud_moo` does
`Cow::from(cow.to_mut().replace("moo", "MOO"))` in the branch that changes
something and returns the untouched `cow` otherwise, and `CowList` holds
`Cow<'a, [String]>` so `add_cow` — after a `clone` of the list struct — calls
`cows.to_mut().push(…)` to materialize the new vector only for lists that
actually grow, leaving the original borrowed data shared.

## Non-idiomatic

```rust
/// Always allocates, even when the text needs no change at all.
fn shout(input: &str) -> String {
    let mut text = input.to_string(); // unconditional deep copy
    if text.contains("moo") {
        text = text.replace("moo", "MOO");
    }
    text
}

fn main() {
    let unchanged = shout("the cow says neigh");
    assert_eq!(unchanged, "the cow says neigh");
    let changed = shout("the cow says moo");
    assert_eq!(changed, "the cow says MOO");
    // Both calls paid a fresh heap String; the first one threw it away
    // unchanged. With Cow, the unchanged call borrows.
    println!("{} bytes allocated on a path that changes nothing", unchanged.len());
}
```

Worse: the signature commits to ownership before knowing whether anything
changes. Every caller of the read-only path — sanitizing already-clean input,
normalizing an already-lowercase name — pays an allocation and a copy whose
result is byte-identical to the borrow it started from. At the scale of a parser
or a per-line transform that is the majority of calls. `Cow` moves the decision
to the branch that has the information: `shout(Cow)` borrows in the `else`, and
the clone inside `to_mut()` fires exactly where the `if` fires. (In the other
direction the same logic says: if the branch were unconditional, drop the `Cow`
and take/return `String` — deferred cloning that never defers is pure overhead.)

## Related

- [intern-shared-immutable-state-with-rc](intern-shared-immutable-state-with-rc.md) — sharing across many readers where
  `Cow` defers for one consumer; both exist to kill needless `clone`
- [avoid-clone-to-satisfy-borrow-checker](avoid-clone-to-satisfy-borrow-checker.md) — the opposite disease: cloning to
  appease the borrow checker, instead of delaying a real, needed clone
- [store-values-borrow-at-use-site](store-values-borrow-at-use-site.md) — the same borrow-until-forced stance for
  stored data: own it in one place, hand out borrows
- [scope-mut-to-construction](scope-mut-to-construction.md) — another way mutation stays honest: make the
  mutating region explicit, here by making the mutating *call* explicit

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book>

- idiomatic-rust-book — ch09/cow/src/main.rs: `loud_moo` cloning via
  `cow.to_mut().replace(…)` only in the branch that changes the string;
  `CowList { cows: Cow<'a, [String]> }` whose `add_cow` grows through
  `to_mut().push(…)`; `CowVec { cows: Vec<Cow<'a, str>> }`; the `main` showing
  `cow_say_what` printed unchanged after the mutating calls
