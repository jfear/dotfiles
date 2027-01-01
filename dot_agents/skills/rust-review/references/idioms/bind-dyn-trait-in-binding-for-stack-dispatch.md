<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/bind-dyn-trait-in-binding-for-stack-dispatch.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Ascribe `&mut dyn Trait` in the binding to get dynamic dispatch without heap allocation

> TL;DR: when a branch must pick between concrete implementors of one trait for
> a single local consumer, write
> `let x: &mut dyn Trait = if … { &mut a } else { &mut b }` — the ascription
> (spelling the type out on the binding) buys the vtable (the runtime
> function-pointer table), and the values stay on the stack.

## Use when / avoid when

Use when:

- A conditional initialization chooses between concrete types behind one trait —
  the book's shape is stdin vs file, `&mut io::stdin()` vs
  `&mut fs::File::open(arg)?` — and all following code treats them uniformly.
- You want to stop the following code from being monomorphized (compiled afresh
  for each concrete alternative): Rust does that by default, which "bloats the
  code in places where performance is not of the essence", and dynamic dispatch
  must be asked for explicitly — the annotation is the asking.
- The chosen value never leaves the scope: since Rust 1.79.0 the borrow of each
  branch's temporary lives as long as the function does, so one binding suffices
  where the idiom once needed two `let`s with deferred initialization.

Avoid when:

- The erased value must move — returned, stored in a struct, kept beyond the
  branch: that outgrows a borrow of branch-locals, and `Box<dyn Trait>` is the
  honest shape then.
- The set is closed and the dispatch is hot: an enum over the concrete types
  skips the vtable too ([simple-factory-function-returns-enum-or-dyn](simple-factory-function-returns-enum-or-dyn.md),
  [prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md)).
- The trait is not object-safe — `dyn` needs object safety
  ([keep-public-traits-object-safe](keep-public-traits-object-safe.md)).

## Idiomatic

```rust,run
use std::fs;
use std::io::{self, Read};

fn main() -> io::Result<()> {
    let arg = "payload.txt";
    fs::write(arg, b"stack dispatch")?;

    // The type ascription is what gets dynamic dispatch: both arms coerce
    // to one unsized type, backed by a vtable, with the `Stdin`/`File`
    // values themselves living in their own stack storage.
    let readable: &mut dyn Read = if arg == "-" {
        &mut io::stdin()
    } else {
        &mut fs::File::open(arg)?
    };

    let mut text = String::new();
    readable.read_to_string(&mut text)?;
    assert_eq!(text, "stack dispatch");
    fs::remove_file(arg)?;
    println!("read {text} through a stack-backed vtable");
    Ok(())
}
```

## Non-idiomatic

```rust,run
use std::fs;
use std::io::{self, Read};

fn main() -> io::Result<()> {
    let arg = "payload.txt";
    fs::write(arg, b"stack dispatch")?;

    // Same dispatch, same ascription habit — but the reader is boxed,
    // a heap allocation and a pointer hop for a value that never
    // outlives this function.
    let mut readable: Box<dyn Read> = if arg == "-" {
        Box::new(io::stdin())
    } else {
        Box::new(fs::File::open(arg)?)
    };

    let mut text = String::new();
    readable.read_to_string(&mut text)?;
    assert_eq!(text, "stack dispatch");
    fs::remove_file(arg)?;
    Ok(())
}
```

Worse: `Box::new` sends the `File` (or `Stdin`) to the heap and adds a pointer
hop to every read, to buy a lifetime this scope never uses — the pattern's whole
advantage is "we do not need to allocate anything on the heap", because the
compiler knows each value's size (the `Stdin`/`File` slots are sized locals; the
`dyn Read` type itself is unsized — its size is not known at compile time) and
that each borrowed value outlives what is borrowed from it. The generic
alternative — no ascription at all — is not wrong either, just a different
trade: wrap the consumer in a generic `fn consume<R: Read>` and there is no
vtable, but the consumer is now monomorphized once per concrete alternative,
which is exactly the code bloat this idiom exists to avoid where performance is
not the essence. Two notes on honesty: the ascription is required in *both*
forms ("we still need to describe the type to get dynamic dispatch") — the idiom
is choosing `&mut dyn` over `Box<dyn>`, not choosing dispatch over generics; and
the single-binding shape relies on Rust 1.79.0's temporary lifetime extension
for `&`/`&mut`, before which the stack version needed two `let` bindings with
deferred conditional initialization.

## Related

- [prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) — the dispatch decision at
  large; this note is the erased-but-stack-local corner of it
- [use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md) — collections own their elements, so
  they need the `Box<dyn Trait>` form this idiom replaces
- [keep-public-traits-object-safe](keep-public-traits-object-safe.md) — no object safety, no `dyn` to bind
- [avoid-monomorphization-at-crate-boundaries](avoid-monomorphization-at-crate-boundaries.md) — the same code-size instinct
  applied to public generic surfaces
- [simple-factory-function-returns-enum-or-dyn](simple-factory-function-returns-enum-or-dyn.md) — for a closed set, an enum of
  the concrete types dispatches without vtable or heap

## Sources

Upstream: <https://github.com/rust-unofficial/patterns>

- patterns — src/idioms/on-stack-dyn-dispatch.md:
  `let readable: &mut dyn io::Read = if arg == "-" { &mut io::stdin() } else { &mut fs::File::open(arg)? }`
  — "we need to describe the type to get dynamic dispatch"; motivation:
  monomorphization by default bloats code where performance is not of the
  essence; advantages: no heap allocation and no monomorphizing the following
  code for both `File` and `Stdin`; the `Box<dyn io::Read>` comparison;
  discussion: Rust 1.79.0 extends temporary lifetimes of `&`/`&mut` within the
  function scope, retiring the two-`let` deferred-initialization workaround
