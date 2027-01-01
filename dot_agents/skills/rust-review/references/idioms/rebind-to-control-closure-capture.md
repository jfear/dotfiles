<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/rebind-to-control-closure-capture.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Rebind in a nested scope to choose how a closure captures each variable

> TL;DR: a closure is an expression — wrap its definition in a block that
> rebinds each variable (leave alone, clone, or borrow) exactly as the closure
> needs, then `move`.

## Use when / avoid when

Use when:

- A closure needs several environment variables under different policies — move
  one, clone a shared handle for another, borrow a third — which a bare `move`
  or a bare closure cannot express.
- You clone an `Arc`/`Rc` before `thread::spawn` and the alternative is
  inventing `config1`, `config2` names in the enclosing scope.

Avoid when:

- Every variable wants the same treatment — plain `move ||` or a plain borrowing
  closure says it with less indentation and no extra bindings.
- The closure escapes to a longer lifetime than a borrow survives — a rebinding
  that borrows (`let num3 = num3.as_ref();`) is fine for a local closure but
  cannot ride into a spawned thread; there the capture must be a move or a
  handle clone ([move-closures-when-capturing-ownership](move-closures-when-capturing-ownership.md)).

## Idiomatic

```rust
use std::rc::Rc;

fn main() {
    let num1 = Rc::new(1);
    let num2 = Rc::new(2);
    let num3 = Rc::new(3);

    let sum = {
        let num2 = num2.clone();
        let num3 = num3.as_ref();
        move || *num1 + *num2 + *num3
    };

    assert_eq!(sum(), 6);
    assert_eq!(Rc::strong_count(&num2), 2);
    assert_eq!(Rc::strong_count(&num3), 1);
    println!("moved num1, cloned num2, borrowed num3 — one closure, three policies");
}
```

Inside the block, each variable is re-prepared under its own capture policy and
the `move` closure takes exactly what the rebindings hold: `num1` moves,
`num2`'s clone moves, `num3`'s borrow moves in as a reference. The captures are
grouped with the closure definition, keep the surrounding names, and anything
unused drops at the block's end. Elements of Rust sells the same shape for
threads: since "a closure definition is an expression", each `thread::spawn`
takes a block that clones the `Arc` it owns and returns `move || ...` — no
`config1`/`config2` litter.

## Non-idiomatic

```rust
use std::rc::Rc;

fn main() {
    let num1 = Rc::new(1);
    let num2 = Rc::new(2);
    let num3 = Rc::new(3);

    let num2_cloned = num2.clone();
    let num3_borrowed = num3.as_ref();
    let sum = move || *num1 + *num2_cloned + *num3_borrowed;

    assert_eq!(sum(), 6);
    println!("works, but the capture scaffolding outlives the closure definition");
}
```

Worse (the shape the patterns book explicitly contrasts): the per-capture
preparation happens in the enclosing scope, so `num2_cloned` and `num3_borrowed`
stay reachable from every later statement — reachable by accident, and alive
(holding a refcount and a borrow) even if the closure never consumes them. The
purpose of each binding is separated from the closure it serves, and the
suffixed names proliferate as closures multiply.

## Related

- [move-closures-when-capturing-ownership](move-closures-when-capturing-ownership.md) — the `move` half of the story:
  what `move` can take, and when it must
- [shadow-mut-as-immutable-after-setup](shadow-mut-as-immutable-after-setup.md) — rebinding in service of mutability
  policy instead of capture policy
- [return-closures-as-impl-fn](return-closures-as-impl-fn.md) — when the closure is returned from a factory:
  the rebinding block still chooses each capture, but `move` is required

## Sources

Upstream: <https://github.com/rust-unofficial/patterns> ,
<https://github.com/ferrous-systems/elements-of-rust>

- patterns — src/idioms/pass-var-to-closure.md ("Pass variables to closure"):
  rebinding in a separate scope to move one variable, clone another, borrow a
  third; the contrasted pre-bound `num2_cloned`/`num3_borrowed` shape; the
  advantages (grouping, same names, timely drop) and the cost (extra
  indentation)
- elements-of-rust — README.md, "Blocks for Clarity → Closure Capture": "a
  closure definition is an expression. Anywhere a closure is accepted, we could
  use a block that evaluates to a closure"; blocks cloning an `Arc` per
  `thread::spawn` to avoid `config1`/`config2` names, pattern seen in salsa
