<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/extend-foreign-types-via-extension-traits.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Add methods to foreign types with extension traits, not free functions

> TL;DR: to bolt behavior onto a type you don't own, define `trait MyExt` and
> implement it for that type — orphan rules (you own the trait, they own the
> type) make it legal and callers get chainable, discoverable method syntax.

## Use when / avoid when

Use when:

- You want a method on a foreign type (`Vec<T>`, `str`, std iterators): Rust's
  coherence rules forbid inherent impls there but allow implementing *your*
  trait for *their* type.
- The extension should reach every type meeting a bound, not one concrete type:
  blanket the trait over the bound (one impl covering every matching type:
  `impl<I: DoubleEndedIterator> … for I`) and the method appears on all of them.
- You want the surface opt-in: callers pull the methods in with
  `use mycrate::MyExt`, and the trait is where the docs and backlinks for the
  extension live.

Avoid when:

- You own the type — a plain inherent `impl` block needs no trait at all. If the
  type is foreign and you want to own its identity, wrap it in a newtype (a
  one-field tuple struct) instead.
- The method name might one day arrive in std: inherent methods take precedence
  over trait methods, so a future std `Vec::reversed` would silently replace
  your trait's version at every call site — pick clearly additive names (the
  `*Ext` suffix) or a newtype when the implementation must be guaranteed.
- The helper is private glue inside one crate and no call site wants dot syntax;
  this rule is about the shape of *user-facing* extensions.

## Idiomatic

```rust
// The chapter's naming convention: extension traits end in `Ext`.
// Orphan rules: implementing *our* trait for *their* Vec is legal.
trait ReverseExt<T> {
    fn reversed(&self) -> Vec<T>;
}

impl<T> ReverseExt<T> for Vec<T>
where
    T: Clone,
{
    fn reversed(&self) -> Vec<T> {
        self.iter().rev().cloned().collect()
    }
}

fn main() {
    let forward = vec![1, 2, 3];
    assert_eq!(forward.reversed(), vec![3, 2, 1]);
    assert_eq!(forward, vec![1, 2, 3]);
}
```

## Non-idiomatic

```rust
fn reversed<T: Clone>(v: &[T]) -> Vec<T> {
    v.iter().rev().cloned().collect()
}

fn main() {
    let forward = vec![1, 2, 3];
    assert_eq!(reversed(&forward), vec![3, 2, 1]);
}
```

Worse: the same code, but verb-first. `reversed(&forward)` breaks chains —
composition reads inside-out (`reversed(&dedup(&xs))`) where the trait version
flows left-to-right (`xs.dedup().reversed()`), and the `&forward`-as-first-arg
shape is what method receivers exist to avoid. Callers also can't *find* the
function: it appears in no `.` completion, no docs page for `Vec`, no backlinks
to the type it extends — a trait impl documents itself on the type. The trait
form scales too: the chapter's second extension, `DoubleEndedIteratorExt`, names
`DoubleEndedIterator` as a supertrait (a required bound on the trait) and
blanket-implements the extension for it, so `to_reversed()` attaches to every
double-ended iterator (`forward.iter().to_reversed()`) — a free function either
names one concrete type or floats unattached beside all of them. The import is
the opt-in and the conflict manager: `use mycrate::ReverseExt` says whose
`reversed` you get, and two crates' same-named extension traits collide at the
`use`, not silently at each call.

## Related

- [grant-capabilities-with-blanket-impls](grant-capabilities-with-blanket-impls.md) — the mechanism the chapter pairs
  with this one: blanket the extension over a bound to reach many types
- [prefer-methods-over-free-functions](prefer-methods-over-free-functions.md) — the general (contested) method-side
  of this choice; this note is the foreign-type case where traits are the only
  legal way to get a receiver
- [prefer-free-functions-over-doer-objects](prefer-free-functions-over-doer-objects.md) — the counter-side: free functions
  stay fine internally; the extension trait earns its ceremony on user-facing
  chains
- [use-newtype-to-distinguish-same-shaped-values](use-newtype-to-distinguish-same-shaped-values.md) — the alternative when you
  want to own the type outright instead of decorating it from outside

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book>

- idiomatic-rust-book — ch07/extension-traits/src/main.rs: `ReverseExt` gives
  `Vec<T>` (`T: Clone`) a `.reversed()` method, and `DoubleEndedIteratorExt`
  declares `DoubleEndedIterator` as a supertrait and blanket-implements over it
  so `forward.iter().to_reversed()` works on any double-ended iterator — both
  traits named with the `Ext` suffix, both used as method syntax at the call
  site
