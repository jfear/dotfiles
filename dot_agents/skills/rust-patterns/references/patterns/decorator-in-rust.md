<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/decorator-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Decorator in Rust — not a pattern to port: wrapping types that re-implement the trait are how std itself is built

> TL;DR: Decorator survives as idiomatic Rust outright — a newtype (a
> single-field wrapper struct) holding a `Box<dyn Trait>` (or generic
> `T: Trait`) that implements the same trait, adds behavior, and delegates the
> rest — because std's I/O and iterator adapters are exactly that construction,
> stacked in any order.

## The pattern (OOP origin)

### Intent

Attach additional responsibilities to an object dynamically, as a flexible
alternative to subclassing: wrapper objects that keep the interface while adding
behavior around the delegated call.[^1]

### Motivation

Behaviors that combine — a text stream that is *also* encrypted, *also*
compressed, *also* logged — explode into subclasses under inheritance (k
combinations of n features). Decorator instead places each behavior in a wrapper
around the component: the wrapper is-a component (same interface), so wrappers
stack, and the client sees one interface at every layer.[^1]

### Structure

```text
        +--------------------+
        |     Component      |
        |  + operation()     |  the client sees only
        +--------------------+  this interface
          ^          ^
          |          |
 +----------------+  | implements
 | Concrete       |  |
 | Component      |  |
 | (the payload)  |  |
 +----------------+  |
          ^          |
          |  wraps   |
   +-----------------+--------+
   |       Decorator          |
   |  - wrapped: Component    |-----> Component
   |  + operation() {         |        (delegates,
   |      before; wrapped.op; |         adds behavior)
   |      after }             |
   +--------------------------+
        ^            ^
   +----------+   +----------+
   | Conc.    |   | Conc.    |   stackable in any
   | Dec. A   |   | Dec. B   |   order, at runtime
   +----------+   +----------+
```

### Consequences

Behavior is chosen by composition at construction, not baked into a type;
combinations stay linear in features instead of exponential. The Gang of Four
(GoF) themselves note the cost: designs with many little wrapper objects are
flexible but harder to instantiate and debug — "reusing a decorator is easier
than understanding it."[^1]

## The Rust rendering

Rust needs no translation because the standard library is written this way.
Design-patterns-rust's entire Rust-decorator example is std: a buffered reader
decorates a cursor over input data — `BufReader::new(Cursor::new(..))` — each
layer an ordinary type that implements the same `Read` trait as its wrapped
value.[^2] The mechanics: the decorator holds the component as a generic
`R: Read` (static stack, decided at compile time) or a `Box<dyn Read>` (runtime
stack), implements `Read` itself, does its own work inside the method, and
delegates the rest. Williams renders it over his own trait — logging, timing,
caching, and range-validation decorators each `impl Expression` around an
`inner: Box<dyn Expression>`, forwarding incidental methods untouched.[^3]

A read-counting decorator stacked over std's own decorator, wrapping a FASTA
buffer:

```rust,warn
use std::io::{BufReader, Cursor, Read};

// A decorator over std's component interface: wraps any reader,
// implements Read, and counts FASTA headers while delegating.
struct HeaderCounting<R: Read> {
    inner: R,
    headers: usize,
}

impl<R: Read> HeaderCounting<R> {
    fn new(inner: R) -> Self {
        Self { inner, headers: 0 }
    }

    fn headers(&self) -> usize {
        self.headers
    }
}

impl<R: Read> Read for HeaderCounting<R> {
    fn read(&mut self, buf: &mut [u8]) -> std::io::Result<usize> {
        let n = self.inner.read(buf)?;
        // '>' is a single byte, so chunk boundaries can never split it.
        self.headers += buf[..n].iter().filter(|&&b| b == b'>').count();
        Ok(n)
    }
}

fn main() -> std::io::Result<()> {
    let fasta = ">rna-001\nACGTACGT\n>rna-002\nGGCCTTAA\n";

    // Stacking: our decorator wraps a std decorator wraps a std source.
    let mut counter = HeaderCounting::new(BufReader::new(Cursor::new(fasta)));
    let mut sink = Vec::new();
    let mut chunk = [0u8; 7]; // small buffer: many delegated read() calls
    loop {
        let n = counter.read(&mut chunk)?;
        if n == 0 {
            break;
        }
        sink.extend_from_slice(&chunk[..n]);
    }

    assert_eq!(counter.headers(), 2);
    assert_eq!(String::from_utf8(sink).expect("fasta input is utf-8"), fasta);
    println!("wrapped readers stack; every layer stays a Read");
    Ok(())
}
```

Why the rendering takes this shape: traits are open — any type you own may
implement any trait — so "keeps the interface while adding behavior" is just
*implement the trait yourself and delegate inside it*. Generic decorators
(`HeaderCounting<R>`) cost no vtable (the runtime dispatch table) and are the
norm in std; `Box<dyn Trait>` layers are the runtime-order version, the same
choice [composite-in-rust](composite-in-rust.md) makes for children. The write-time rule, including
the state-a-decorator-may-carry next to `inner`, is
[render-decorator-as-wrapping-impl](../../../rust-review/references/idioms/render-decorator-as-wrapping-impl.md).

## When it earns its keep

- Optional, stackable, caller-chosen behavior around one operation: logging,
  timing, retrying, caching, validation — Williams's four `Expression`
  decorators all wrap the same trait without knowing each other.[^3]
- The component interface is already generic at every layer (`Read`, `Write`,
  iterator combinators), so decorators compose for free in any order.[^2]
- The wrapper needs its own state beside the delegate — a counter, a cache slot
  (behind `RefCell`, the runtime-checked cell that allows mutation through
  `&self`).

## When the language ate it

Nothing — the honest verdict is that the pattern *is* the idiom; the Rust
renderer is the OOP original with the class ceremony removed. Two cautions still
apply. A wrapper that changes the interface is an adapter, not a decorator
([adapter-in-rust](adapter-in-rust.md)); one that only gates access before delegating is a proxy
([proxy-in-rust](proxy-in-rust.md)). And behavior every user of the type must have
unconditionally belongs *in* the type — a permanent decorator for invariant
behavior is one indirection buying nothing. As evidence of how native the shape
is, std's iterator pipeline is decorators all the way down:

```rust
fn main() {
    // map, filter, count: each adapter wraps a reader of items and
    // implements the same trait, adding behavior — decorators by GoF's
    // definition, in std, on the type-system's happy path.
    let long_ids = ["rna-001", "rna-002", "bad"].iter().map(|id| id.len()).filter(|&len| len > 4).count();

    assert_eq!(long_ids, 2);
    println!("iterator adapters: the decorator pattern, ambient");
}
```

## Related

- [render-decorator-as-wrapping-impl](../../../rust-review/references/idioms/render-decorator-as-wrapping-impl.md) — the write-time rule: a wrapping impl
  of the same trait, composed at construction
- [adapter-in-rust](adapter-in-rust.md) — the wrapping sibling that *translates* the interface
  instead of preserving it
- [proxy-in-rust](proxy-in-rust.md) — the wrapping sibling that gates access rather than adds
  behavior
- [composite-in-rust](composite-in-rust.md) — same `Box<dyn Trait>` delegation mechanics, one child
  decorated versus many children composed
- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — the one structural-pattern note
  where the answer to "does Rust cover it?" is "Rust is built out of it"

## References

[^1]: Gamma, Helm, Johnson, Vlissides. *Design Patterns: Elements of Reusable
    Object-Oriented Software*. Addison-Wesley, 1994. ISBN 0-201-63361-2.
    (Intent, subclass-explosion motivation, wrapper-delegation structure and the
    many-small-objects consequence.)

[^2]: RefactoringGuru/design-patterns-rust — `structural/decorator`: std I/O as
    the pattern's Rust exemplar — a buffered reader decorating a vector reader,
    `BufReader::new(Cursor::new(..))`:
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/structural/decorator>
    — ideas paraphrased only (CC BY-NC-ND 4.0).

[^3]: Williams. *Design Patterns and Best Practices in Rust*, ch6 —
    `ch6/correct-calculator/src/decorator.rs`: logging, timing, caching, and
    range-validating wrappers each implementing `Expression` around
    `inner: Box<dyn Expression>`, with incidental methods forwarded. Repo (MIT),
    ideas adapted with attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>.
