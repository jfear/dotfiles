<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/move-closures-when-capturing-ownership.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Use `move` closures when the closure must outlive or consume the captured value

> TL;DR: annotate with `move` when the closure needs to own what it captures —
> because it is returned, spawned, or because its body consumes the value.

## Use when / avoid when

Use when:

- The closure's body consumes a captured value — it returns the `String`, drops
  it, or passes it on — so the value's owner must become the closure.
- The closure escapes the scope that owns the captures: returned as `impl Fn`,
  handed to `thread::spawn`, or stored in a struct field. Without `move` the
  capture is a borrow, and the borrow cannot outlive its owner.

Avoid when:

- The closure only reads or mutates values that outlive it — a plain borrowing
  closure keeps the caller's options open; `move` then forces clones the type
  checker did not ask for.
- The environment holds more than the closure should take — bare `move` grabs
  everything by ownership; rebind per-variable in a block first
  ([rebind-to-control-closure-capture](rebind-to-control-closure-capture.md)).

## Idiomatic

```rust
fn greeter(name: String) -> impl Fn() -> String {
    move || format!("hello, {name}")
}

fn main() {
    let cookie = String::from("cookie");
    let consume = move || cookie;
    assert_eq!(consume(), String::from("cookie"));

    let hello = greeter(String::from("ada"));
    assert_eq!(hello(), "hello, ada");
    println!("`move` handed ownership into both closures");
}
```

`move || cookie` is the book's `consumer` example: the `String` moves into the
closure, and the closure is now its owner — which is also why the book notes a
second `consumer()` call is a compile error: a `FnOnce` closure (callable only
once) consumes its captures, so there is nothing left to move out on a second
call. In `greeter`, `move` is what lets the returned `impl Fn()` carry `name`
past the function's scope: the closure owns its environment, so nothing points
back into a dead frame.

## Non-idiomatic

```rust,ignore
// fails: closure may outlive the current function, but it borrows `name`, which is owned by the current function
fn greeter(name: String) -> impl Fn() -> String {
    || format!("hello, {name}")
}

fn main() {
    let greet = greeter(String::from("ada"));
    println!("{}", greet());
}
```

Worse (this *cannot compile*): without `move` the closure borrows `name`, but
the returned `impl Fn()` has no lifetime tie to `name`'s owner — the compiler
reports E0373 and suggests the `move` keyword outright. The tempting workaround
is to clone `name` before defining the closure and call it `name_owned`; that
compiles, but it pays an allocation to dodge a one-word annotation, and the
clone-with-suffix-name proliferates per closure. `move` says the truth: the
closure takes what it captures.

## Related

- [rebind-to-control-closure-capture](rebind-to-control-closure-capture.md) — when `move` would take too much:
  rebind per variable in a block before the `move`
- [avoid-clone-to-satisfy-borrow-checker](avoid-clone-to-satisfy-borrow-checker.md) — the clone-instead-of-`move` reflex
  is the same anti-pattern this rule's E0373 tempts you into
- [store-values-borrow-at-use-site](store-values-borrow-at-use-site.md) — the mirror discipline: own the value,
  borrow where used; `move` chooses the owner deliberately

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book>

- idiomatic-rust-book — ch03/closures/src/main.rs:
  `let consumer = move || consumable;` moving a `String` into the closure, with
  the annotated follow-up `// consumer(); error!` showing the capture was
  consumed, alongside borrowing and `fn`-argument closures in the same tour
