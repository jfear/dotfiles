<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/render-decorator-as-wrapping-impl.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Render Decorator as a wrapping impl of the same trait, composed at construction

> TL;DR: cross-cutting behavior goes in a new type holding `Box<dyn Trait>` (or
> a generic `R: Trait`) and implementing the same trait — std I/O is the model:
> `BufReader::new(Cursor::new(..))` stacks readers, each one `impl Read`.

## Use when / avoid when

Use when:

- One operation needs optional, stackable side behavior around it — Design
  Patterns and Best Practices in Rust (DPBP) ch6 wraps its `Expression` trait
  four times over: logging, timing, caching, and range validation, each
  `impl Expression for *Expression` forwarding `to_string`/`precedence` to the
  wrapped `inner: Box<dyn Expression>`.
- You want the behavior chosen by the caller at construction, not by the base
  type: design-patterns-rust's model is std — "a buffered reader decorates a
  vector reader adding buffered behavior", `BufReader::new(Cursor::new(..))`,
  both `impl Read`, any order of stacking.
- The wrapper may carry its own state (a logger handle, a cache slot) next to
  `inner` — DPBP's `LoggingExpression { inner, logger }` and
  `CachingExpression { inner, last_result: RefCell<Option<f64>> }`.

Avoid when:

- The wrapper would change the interface rather than add to it — that is an
  adapter ([render-adapter-over-local-target-trait](render-adapter-over-local-target-trait.md)) — or only gate access
  before delegating ([gate-service-with-proxy-same-trait](gate-service-with-proxy-same-trait.md)).
- The behavior applies to every user of the type unconditionally — put it in the
  type itself; a permanent decorator for invariant behavior is one hop of
  indirection buying nothing.
- The stack would be deep and hot: each layer is a vtable call (a lookup in the
  runtime dispatch table) plus (for `Box<dyn _>`) an allocation; a generic
  wrapper is cheaper where the stack is compile-time-fixed
  ([prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md)).

## Idiomatic

```rust
use std::io::{BufReader, Cursor, Read};

// std is the model (design-patterns-rust): BufReader decorates any Read.
// Here one decorator over std's Read — generic inner so the stack below
// compiles to straight calls; Box<dyn Read> is the runtime-stackable variant.
struct CountingReader<R: Read> {
    inner: R,
    reads: usize,
    bytes: usize,
}

impl<R: Read> CountingReader<R> {
    fn new(inner: R) -> Self {
        Self { inner, reads: 0, bytes: 0 }
    }
}

impl<R: Read> Read for CountingReader<R> {
    fn read(&mut self, buf: &mut [u8]) -> std::io::Result<usize> {
        self.reads += 1;
        let read = self.inner.read(buf)?;
        self.bytes += read;
        Ok(read)
    }
}

fn main() -> std::io::Result<()> {
    // The decorator wraps std's own decorator wrapping a source.
    let mut input = CountingReader::new(BufReader::new(Cursor::new("Input data")));
    let mut buf = String::new();
    input.read_to_string(&mut buf)?;
    assert_eq!(buf, "Input data");
    assert!(input.reads >= 1);
    assert_eq!(input.bytes, 10);
    println!("decorated reader: {} reads, {} bytes", input.reads, input.bytes);
    Ok(())
}
```

The decorator *is* an `impl Read`: callers hand it anywhere a `Read` goes, and
it adds counting without `BufReader` or `Cursor` knowing — the open/closed move
DPBP makes explicit in its `Expression` tree
([express-problems-as-mini-language](express-problems-as-mini-language.md) builds the tree being decorated here).
DPBP ch6 keeps its stacks dynamic (`inner: Box<dyn Expression>`,
`Box<dyn Logger>`) so a calculator can bolt logging onto *some* expressions at
runtime; the generic `R: Read` version above is the same shape with the layer
fixed at compile time. Both sources pay a forwarding tax worth naming:
`LoggingExpression` re-implements `to_string` and `precedence` as `self.inner.…`
— every trait method a decorator forgets to forward is a behavioral hole, which
is exactly why std's decorators all wrap one tiny trait.

## Non-idiomatic

```rust
use std::io::Read;

// The "extend the struct with flags" alternative to wrapping: every
// cross-cutting behavior is a constructor bool inside one reader type.
struct ConfigurableReader {
    data: Vec<u8>,
    position: usize,
    buffered: bool,
    counting: bool,
    reads: usize,
}

impl ConfigurableReader {
    fn new(data: &str, buffered: bool, counting: bool) -> Self {
        Self {
            data: data.as_bytes().to_vec(),
            position: 0,
            buffered,
            counting,
            reads: 0,
        }
    }
}

impl Read for ConfigurableReader {
    fn read(&mut self, buf: &mut [u8]) -> std::io::Result<usize> {
        if self.counting {
            self.reads += 1;
        }
        // `buffered` is checked but changes nothing here — that is the point:
        // the flag has already leaked through the API without earning a type.
        let chunk = if self.buffered {
            (buf.len() * 8).min(self.data.len() - self.position)
        } else {
            buf.len().min(self.data.len() - self.position)
        };
        buf[..chunk].copy_from_slice(&self.data[self.position..self.position + chunk]);
        self.position += chunk;
        Ok(chunk)
    }
}

fn main() -> std::io::Result<()> {
    let mut input = ConfigurableReader::new("Input data", true, true);
    let mut buf = String::new();
    input.read_to_string(&mut buf)?;
    assert_eq!(buf, "Input data");
    println!("one type now knows about buffering, counting, and both flags");
    Ok(())
}
```

Worse: instead of compositing behaviors, the struct absorbs them. Every added
cross-cutting concern is a new field, a new constructor argument, and new
branches in the hot path — the type now depends on all its possible behaviors,
and callers who want neither flag still pass `(false, false)` (see
[replace-bool-params-with-named-types](replace-bool-params-with-named-types.md) on why flag arguments go wrong in
pairs). New combinations can't be built by outsiders at all: they must edit the
struct, while `CountingReader<BufReader<Cursor<..>>>` composes at call sites
from std pieces. DPBP ch6's four decorators — logging, timing, caching,
range-checking — exist independently precisely so a calculator wires
`CachingExpression::new(LoggingExpression::new(..))` per need; as flags that
became one struct with four booleans and sixteen `if`s.

## Related

- [render-adapter-over-local-target-trait](render-adapter-over-local-target-trait.md) — same wrapping mechanic, opposite
  intent: adapter translates the interface, decorator preserves it
- [gate-service-with-proxy-same-trait](gate-service-with-proxy-same-trait.md) — the wrapper that controls access
  instead of adding behavior
- [render-composite-as-trait-object-tree](render-composite-as-trait-object-tree.md) — a decorator stack is a one-child
  tree over a trait object
- [prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) — generic inner vs
  `Box<dyn _>` inner in the wrapper field
- [replace-bool-params-with-named-types](replace-bool-params-with-named-types.md) — the flag-soup alternative this
  note's non-idiomatic block exhibits
- [express-problems-as-mini-language](express-problems-as-mini-language.md) — DPBP decorates its expression tree;
  that tree is the interpreter note's subject

## Sources

Upstream:
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>
, <https://github.com/RefactoringGuru/design-patterns-rust>

- Design-Patterns-and-Best-Practices-in-Rust —
  ch6/correct-calculator/src/decorator.rs:
  `LoggingExpression { inner: Box<dyn Expression>, logger: Box<dyn Logger> }`,
  `TimingExpression`, `CachingExpression` (`last_result: RefCell<Option<f64>>`),
  `RangeValidatingExpression` — four types each `impl Expression`, adding
  behavior around `evaluate` and forwarding `to_string`/`precedence` to `inner`.
- design-patterns-rust — structural/decorator/README.md and main.rs: the std
  model — "a buffered reader decorates a vector reader adding buffered
  behavior",
  `let mut input = BufReader::new(Cursor::new("Input data")); input.read(&mut buf)`,
  i.e. wrappers that stay `impl Read`.
