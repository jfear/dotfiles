<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/mutate-through-mut-references.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Mutate caller data through `&mut` instead of returning a rebuilt copy

> TL;DR: when the caller owns the value and wants it changed, take `&mut` (or
> hand out a `*_mut` view) and edit in place — rebuild-and-return allocates a
> copy and needs a rebind the type system never enforces.

## Use when / avoid when

Use when:

- The caller already owns the value and has no further use for the old version:
  `fn reverse_inplace(s: &mut String)` reuses the caller's allocation where
  `fn reverse(s: &str) -> String` builds a second one.
- A struct owns a collection callers need to edit: hand out
  `fn toppings_mut(&mut self) -> &mut Vec<String>` and let them `push`,
  `retain`, and friends through the view.
- Callers must swap a field's contents: return the old value from
  `std::mem::replace(&mut self.field, new)` — movement out through `&mut`, no
  clone on either side.

Avoid when:

- The caller wants to keep the original and derive a modified sibling — then
  returning a fresh value *is* the feature, and chains read better.
- The rebuild is deliberate construction API: fluent builder setters consume
  `self` and return the new builder by design
  ([builder-setters-consume-self](builder-setters-consume-self.md)).
- Results are being computed rather than the caller's data edited — that is a
  return value, not an out-parameter ([return-values-not-out-params](return-values-not-out-params.md)).

## Idiomatic

```rust,run
#[derive(Debug)]
struct Pizza {
    toppings: Vec<String>,
}

impl Pizza {
    fn new(toppings: Vec<String>) -> Self {
        Self { toppings }
    }

    fn toppings(&self) -> &[String] {
        &self.toppings
    }

    // The mutable view: callers edit the Vec this struct owns, in place.
    fn toppings_mut(&mut self) -> &mut Vec<String> {
        &mut self.toppings
    }

    // Swapping through `&mut` hands the old contents out, cloning nothing.
    fn replace_toppings(&mut self, toppings: Vec<String>) -> Vec<String> {
        std::mem::replace(&mut self.toppings, toppings)
    }
}

fn main() {
    let mut pizza = Pizza::new(vec![
        String::from("tomato sauce"),
        String::from("mozzarella"),
    ]);
    pizza.toppings_mut().push(String::from("pepperoni"));
    pizza.toppings_mut().retain(|t| t != "mozzarella");
    let old = pizza.replace_toppings(vec![String::from("pesto")]);
    assert_eq!(old, ["tomato sauce", "pepperoni"]);
    assert_eq!(pizza.toppings(), ["pesto"]);
    println!("pizza rebuilt in place: {pizza:?}");
}
```

## Non-idiomatic

```rust,run
#[derive(Debug)]
struct Pizza {
    toppings: Vec<String>,
}

impl Pizza {
    fn new(toppings: Vec<String>) -> Self {
        Self { toppings }
    }

    fn toppings(&self) -> &[String] {
        &self.toppings
    }

    // Worse: "removing" a topping clones every topping into a new Pizza.
    fn without_topping(&self, topping: &str) -> Self {
        Self {
            toppings: self
                .toppings
                .iter()
                .filter(|t| t.as_str() != topping)
                .cloned()
                .collect(),
        }
    }
}

fn main() {
    let mut pizza = Pizza::new(vec![
        String::from("tomato sauce"),
        String::from("mozzarella"),
    ]);
    // The edit does nothing unless the caller remembers the rebind.
    pizza = pizza.without_topping("mozzarella");
    assert_eq!(pizza.toppings(), ["tomato sauce"]);
    println!("pizza={pizza:?}");
}
```

Worse: the edit is deep — `without_topping` clones the `Vec` *and* every
`String` in it to change one element — and the actual mutation lives in the
caller's `pizza = ` reassignment, a statement whose omission is silently a
no-op: `without_topping` takes `&self`, so forgetting it compiles and changes
nothing. The `&mut` shapes have no such step to forget: while the view is alive
the borrow checker forbids reading the half-edited value, and the old contents
can even be reclaimed — the idiomatic `replace_toppings` moves them out via
`std::mem::replace`, where the copy style would clone twice to keep both
versions. The idiomatic block is the idiomatic-rust-book's own API
(`Pizza::toppings_mut` handing out `&mut Vec<String>`, `replace_toppings`
swapping through `&mut self`), and the ch04 pass-by-reference companion pairs
the free-function versions to make the choice explicit:
`reverse(s: &str) -> String` for deriving a reversed copy,
`reverse_inplace(s: &mut String)` for flipping the caller's own `String`.

## Related

- [return-values-not-out-params](return-values-not-out-params.md) — the boundary: edit caller-owned data in
  place, but return computed results rather than `&mut` out-params
- [show-mutation-in-self-receiver](show-mutation-in-self-receiver.md) — `&mut self` is the type-level signal that
  a call changes the receiver
- [use-mem-take-to-move-out-of-borrow](use-mem-take-to-move-out-of-borrow.md) — `mem::take`/`mem::replace`, the
  machinery behind `replace_toppings`
- [avoid-clone-to-satisfy-borrow-checker](avoid-clone-to-satisfy-borrow-checker.md) — rebuild-and-clone is usually what
  borrowing instead would have avoided
- [builder-setters-consume-self](builder-setters-consume-self.md) — the sanctioned rebuild: consuming
  `self -> Self` chaining in builder setters
- [accept-borrowed-types-in-signatures](accept-borrowed-types-in-signatures.md) — the read-side twin: `&[String]`
  accessor next to the `&mut Vec<String>` view

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book>

- idiomatic-rust-book — ch04/pass-by-reference/src/main.rs:
  `reverse(s: &str) -> String` vs `reverse_inplace(s: &mut String)` — both
  shapes in one module, the in-place version clearing and refilling the caller's
  own `String`, each with its own tests
- idiomatic-rust-book — ch04/pizza/src/main.rs:
  `toppings_mut(&mut self) -> &mut Vec<String>` exposes a mutable view of the
  owned field; `set_toppings` and `replace_toppings` (via `std::mem::replace`)
  change the field through `&mut self`
