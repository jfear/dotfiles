<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/on-stack-dynamic-dispatch-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# On-stack dynamic dispatch in Rust — one ascription buys the vtable: `let r: &mut dyn Trait = if … else …` dispatches between implementors with no heap and no monomorphization, though whether to erase at all rather than go generic is the contested seam *(contested)*

> TL;DR: when a branch picks between concrete implementors of one trait for a
> consumer in the same scope, the type ascription `&mut dyn Trait` coerces both
> arms to one unsized, vtable-dispatched type while the values stay on the stack
> — no `Box`, no generic blow-up; the community book's two-`let`
> deferred-initialization workaround is retired (Rust 1.79), and its
> monomorphization-phobia competes with the `impl Trait`-era habit of just
> making the consumer generic.

## The problem in unidiomatic Rust

The CLI shape: input comes from stdin or a path, chosen at runtime. Duplicating
the whole downstream pipeline per branch is absurd; making it generic,
`fn process<R: Read>(...)`, means the compiler emits and optimizes a complete
copy of the pipeline for *each* alternative — fine on a hot path, "bloat… in
places where performance is not of the essence", costing compile time and
cache.[^1] So: dynamic dispatch — "Rust monomorphises code by default… Rust
allows us to use dynamic dispatch, but we have to explicitly ask for it."[^1]
Dynamic dispatch goes through a *vtable* — one table of the trait's method
pointers per concrete type — and `dyn Trait` is an *unsized* type, the concrete
implementor erased: the reference carries a data pointer plus that table. The
question the pattern answers is *how to ask without paying heap*:
`Box<dyn Read>` allocates a `Stdin` or `File` that never outlives the function,
buying a lifetime the scope does not use.

## The Rust rendering

Ask in the binding:

```rust,warn
use std::fs;
use std::io::{self, BufRead, BufReader, Write};

fn main() -> io::Result<()> {
    let path = "reads.fastq";
    {
        let mut fastq = io::BufWriter::new(fs::File::create(path)?);
        for id in 1..=2 {
            writeln!(fastq, "@read_{id}\nACGT\n+\nIIII")?;
        }
    }

    // The ascription is the explicit ask for dynamic dispatch: both arms
    // coerce to one unsized type behind a vtable; the Stdin/File values
    // keep their own stack storage and live as long as `reader`.
    let reader: &mut dyn BufRead = if path == "-" {
        &mut BufReader::new(io::stdin())
    } else {
        &mut BufReader::new(fs::File::open(path)?)
    };

    let records = reader.lines().step_by(4).count();
    assert_eq!(records, 2);
    fs::remove_file(path)?;
    println!("{records} records through one stack-backed vtable");
    Ok(())
}
```

"We need to describe the type to get dynamic dispatch"[^1] — without the
ascription (the type spelled out on the binding) the arms must unify to one
concrete type and the idiom dissolves. The advantages are exactly the `Box`'s
costs declined: "we do not need to allocate anything on the heap. Neither do we
need to initialize something we won't use later, nor do we need to monomorphize
the whole code that follows to work with both `File` or `Stdin`."[^1]

The idiom's own history is part of what makes it contested. As written, the
community book's page dates from the era where the *point* was "deferred
conditional initialization": before Rust 1.79.0 the temporary borrowed in a
branch died at the `if` expression, so the pattern needed two bindings — a
`let mut source;` declared outside, assigned in one arm, borrowed into the `dyn`
binding — which the book concedes "made up more moving parts than the
`Box`-based version".[^1] Since 1.79.0, "the compiler will automatically extend
the lifetimes of temporary values within `&` or `&mut` as long as possible
within the scope of the function"[^1] — the single-line form above is the whole
idiom, and the book files its disadvantage under *gone*: "this disadvantage is
now gone. Yay!"[^1]

*(contested)* **Position one — the community book: the ascription is the idiom,
because asking for erasure is a deliberate size decision.** Rust monomorphizes
by default, dynamic dispatch must be explicitly requested, and where performance
is *not* the essence the vtable is the cheaper trade: one copy of the consumer,
no per-type codegen, "costing compile time and cache usage" otherwise.[^1] On
this reading `&mut dyn` at the branch point is not a fallback from generics but
the default for *local, branch-selected* dispatch.

**Position two — the `impl Trait` era: the consumer stays generic until codegen
proves otherwise.** With `impl Trait` in argument position, keeping the pipeline
static costs nothing at the call site:

```rust,warn
use std::fs;
use std::io::{self, BufRead, BufReader, Write};

fn count_reads(reader: impl BufRead) -> usize {
    reader.lines().step_by(4).count()
}

fn main() -> io::Result<()> {
    let path = "reads2.fastq";
    {
        let mut fastq = io::BufWriter::new(fs::File::create(path)?);
        writeln!(fastq, "@r1\nACGT\n+\nIIII")?;
    }

    let from_file = count_reads(BufReader::new(fs::File::open(path)?));
    let from_buffer = count_reads(&b"@r2\nACGT\n+\nIIII"[..]);
    assert_eq!(from_file + from_buffer, 2);
    fs::remove_file(path)?;
    println!("static dispatch: one monomorphization per real input type");
    Ok(())
}
```

The matching write-time rule [bind-dyn-trait-in-binding-for-stack-dispatch](../../../rust-review/references/idioms/bind-dyn-trait-in-binding-for-stack-dispatch.md)
states this position's fairness plainly: the generic alternative "is not wrong
either, just a different trade" — no vtable, but the consumer is monomorphized
once per concrete alternative, "which is exactly the code bloat this idiom
exists to avoid *where performance is not the essence*."[^2] So the seam is
scope, not syntax: erase when the consumer is big, called from many branch
points, or must hold heterogeneous values — stay generic when it is small, hot,
or a single helper. The book itself wrote its page as a lifetime workaround;
once 1.79 dissolved the workaround, what remains contestable is only the codegen
argument.[^1] [^2]

The erased value that must *move* — returned, stored, kept past the branch —
outgrows a borrow of branch-locals, and the `Box<dyn Trait>` form is then
honest, not a failure of the idiom; that rule states the boundary ("Avoid when:
the erased value must move").[^2] A function that tries to return the stack form
fails at the signature:

```rust,ignore
use std::fs::File;
use std::io::{self, BufRead, BufReader};

fn open_reader(path: &str) -> io::Result<&mut dyn BufRead> {
    // fails: cannot return value referencing temporary value
    let reader: &mut dyn BufRead = if path == "-" {
        &mut BufReader::new(io::stdin())
    } else {
        &mut BufReader::new(File::open(path)?)
    };
    Ok(reader)
}

fn main() {}
```

Ecosystem lens: blessed.rs lists no on-stack-dispatch crate (checked
2026-12-30)[^3] — the pattern is std plumbing, and the de facto trait it shapes
is `std::io::Read`/`BufRead`, whose stdin-or-path example *is* the
bioinformatics CLI default (`-` meaning stdin, as in samtools/sambamba
conventions).

## When it earns its keep

- Branch-selected sources for one local consumer — the canonical stdin-or-path
  CLI reader — where the value never leaves the scope.[^1]
- A large downstream pipeline you refuse to emit once per alternative; the
  ascription is the explicit opt-out of monomorphization.[^1]
- Where a `Box<dyn Trait>` is already written and the boxed value never moves:
  the `&mut dyn` form drops the allocation and the pointer hop for free.[^1]

## When the language ate it

- The workaround, not the pattern: the two-`let` deferred-initialization form is
  dead since 1.79.0's temporary-lifetime extension for `&`/`&mut`.[^1]
- The consumer is a small helper: `impl Trait` in the argument keeps static
  dispatch and reads better; contest position two on size, not taste.[^2]
- The alternatives are a *closed* set: an enum of the concrete types dispatches
  with `match`, no vtable and no erasure
  ([simple-factory-function-returns-enum-or-dyn](../../../rust-review/references/idioms/simple-factory-function-returns-enum-or-dyn.md)).
- The value must outlive the branch: `Box<dyn Trait>` or an owned enum; the
  stack form borrows locals by design.[^2]
- Heterogeneous *collections*: they own their elements, so they live on the
  `Box<dyn Trait>` rung of the dispatch ladder
  ([use-dyn-for-heterogeneous-collections](../../../rust-review/references/idioms/use-dyn-for-heterogeneous-collections.md)).

## Related

- [bind-dyn-trait-in-binding-for-stack-dispatch](../../../rust-review/references/idioms/bind-dyn-trait-in-binding-for-stack-dispatch.md) — the write-time rule,
  including the pre-1.79 history and the move/stay boundary
- [prefer-static-dispatch-trait-objects-when-open](../../../rust-review/references/idioms/prefer-static-dispatch-trait-objects-when-open.md) — the dispatch decision at
  large; this is the erased-but-stack-local corner
- [simple-factory-function-returns-enum-or-dyn](../../../rust-review/references/idioms/simple-factory-function-returns-enum-or-dyn.md) — closed sets prefer enums
  over either erased form
- [use-dyn-for-heterogeneous-collections](../../../rust-review/references/idioms/use-dyn-for-heterogeneous-collections.md) — where `Box<dyn>` is the right
  answer this idiom deliberately is not
- [keep-public-traits-object-safe](../../../rust-review/references/idioms/keep-public-traits-object-safe.md) — no object safety, no `dyn` to ascribe
- [raii-guard-in-rust](raii-guard-in-rust.md) — both stack values stay owned where they were born;
  cleanup stays `Drop`-automatic either way

## References

[^1]: rust-unofficial. *Patterns* — "On-stack Dynamic Dispatch":
    `let readable: &mut dyn io::Read = if arg == "-" { &mut io::stdin() } else { &mut fs::File::open(arg)? };`
    with "we need to describe the type to get dynamic dispatch"; motivation:
    "Rust monomorphises code by default… it also bloats the code in places where
    performance is not of the essence, thus costing compile time and cache
    usage… we have to explicitly ask"; advantages: no heap allocation, no unused
    initialization, no monomorphizing the following code for both `File` and
    `Stdin`; disadvantages: pre-1.79.0 two `let` bindings with deferred
    initialization, "more moving parts than the `Box`-based version", and "Since
    Rust 1.79.0, the compiler will automatically extend the lifetimes of
    temporary values within `&` or `&mut` as long as possible within the scope
    of the function… this disadvantage is now gone. Yay!":
    <https://github.com/rust-unofficial/patterns/blob/main/src/idioms/on-stack-dyn-dispatch.md>
    (MPL-2.0, attributed paraphrase).

[^2]: The write-time rule [bind-dyn-trait-in-binding-for-stack-dispatch](../../../rust-review/references/idioms/bind-dyn-trait-in-binding-for-stack-dispatch.md) — the
    generic-consumer alternative "is not wrong either, just a different trade",
    monomorphizing per alternative being "exactly the code bloat this idiom
    exists to avoid where performance is not the essence"; the ascription
    required in both `&mut dyn` and `Box<dyn>` forms; the "avoid when the erased
    value must move" boundary.

[^3]: blessed.rs — *Crates for experienced Rust developers*; searched 2026-12-30
    for dynamic-dispatch helper crates, none present:
    <https://blessed.rs/crates>.
