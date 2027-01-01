<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/pass-read-write-by-value.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Take `R: Read` and `W: Write` by value so callers can pass `&mut` sources

> TL;DR: generic reader/writer functions take the reader and writer by value —
> std's blanket `impl Read for &mut R` (one impl covering every `R: Read`) then
> lets a caller hand over `&mut f` instead of `f` and keep using `f` afterwards.

## Use when / avoid when

Use when:

- You are writing a generic function over `io::Read`/`io::Write`: a by-value
  `R: Read`/`W: Write` parameter accepts the owned source *and* a `&mut` borrow
  of it, because std implements `Read`/`Write` for `&mut R` when
  `R: Read`/`W: Write`.
- You are writing an adapter constructor that stores the reader or writer
  (`flate2::GzDecoder::new`, `serde_json::to_writer` style): only by-value
  generics can move the source into the wrapper, and callers still escape
  consumption with `&mut`.
- You are documenting such an API: remind users that a mut reference can be
  passed — new users open a file, hit the consuming call, and believe the reader
  is lost.

Avoid when:

- The signature is not generic over the stream: taking a concrete `File` by
  value strands a caller holding `&mut File`; the guideline is about generic
  parameters, not "always consume".
- The parameter must be a trait object for object-safe method signatures (those
  callable through `dyn`) or because the stream is stored as `Box<dyn Read>`
  anyway — `&mut dyn Read` is then the honest type
  ([keep-public-traits-object-safe](keep-public-traits-object-safe.md)).
- You would box the reader just to satisfy the bound: boxing defeats the
  by-value escape hatch the impls provide.

## Idiomatic

```rust,run
use std::io::{Cursor, Read, Write};

// Both stream parameters generic and by value.
fn upper_one_byte<R: Read, W: Write>(
    mut source: R,
    mut sink: W,
) -> std::io::Result<usize> {
    let mut buf = [0u8; 1];
    let n = source.read(&mut buf)?;
    buf[..n].make_ascii_uppercase();
    sink.write_all(&buf[..n])?;
    Ok(n)
}

fn main() -> std::io::Result<()> {
    // Owned by-value call: the caller gives the reader up after one byte.
    let mut once = Vec::new();
    upper_one_byte(Cursor::new("ferris".as_bytes().to_vec()), &mut once)?;

    // The escape hatch: `&mut source` implements Read too, so the caller
    // keeps `source` and reads the next byte with a second call.
    let mut source = Cursor::new("ferris".as_bytes().to_vec());
    let mut log = Vec::new();
    upper_one_byte(&mut source, &mut log)?;
    upper_one_byte(&mut source, &mut log)?;

    assert_eq!(once, b"F");
    assert_eq!(log, b"FE");
    println!("second byte read via `&mut source`");
    Ok(())
}
```

## Non-idiomatic

```rust,run
use std::io::{Cursor, Read, Write};

// Worse: the trait-object signature fixes dispatch and rejects owned sources.
fn upper_one_byte(source: &mut dyn Read, sink: &mut dyn Write) -> std::io::Result<usize> {
    let mut buf = [0u8; 1];
    let n = source.read(&mut buf)?;
    buf[..n].make_ascii_uppercase();
    sink.write_all(&buf[..n])?;
    Ok(n)
}

fn main() -> std::io::Result<()> {
    // Even a one-shot reader now needs a named `mut` binding to borrow.
    let mut source = Cursor::new("ferris".as_bytes().to_vec());
    let mut log = Vec::new();
    upper_one_byte(&mut source, &mut log)?;
    assert_eq!(log, b"F");
    println!("ok, but at what cost");
    Ok(())
}
```

Worse: the by-reference signature sits on the wrong side of the std impls the
guideline quotes — `impl<'a, R: Read + ?Sized> Read for &'a mut R` (the `?Sized`
bound lets `R` be an unsized type such as `dyn Read` itself) and its `Write`
twin mean a *by-value* generic parameter is the strictly more general choice:
every borrowing caller still works (pass `&mut f`), and owned one-shot sources
work too, while `&mut dyn Read` rejects `upper_one_byte(Cursor::new(..), ..)`
outright, forces a `mut` binding for readers that were never going to be reused,
and routes every call through a vtable (a dynamic-dispatch table of function
pointers). It also forecloses the adapter shape entirely: `GzDecoder::new` and
`serde_json::to_writer` can only be written because they take the stream by
value and can therefore store it — under a `&mut dyn` signature the constructor
would have to rebox or keep a lifetime parameter. The guideline's own note on
usability: document the `&mut` trick, because the user who "opened a file and
wants to read multiple pieces of data" but met a consuming function will
otherwise assume the reader is spent.

## Related

- [accept-borrowed-types-in-signatures](accept-borrowed-types-in-signatures.md) — same generalisation instinct for
  plain data; here the std blanket impls play the role deref coercion plays for
  `&str`
- [let-callers-own-allocations](let-callers-own-allocations.md) — by-value streams hand the caller the choice
  of handing the resource over or borrowing it out
- [keep-public-traits-object-safe](keep-public-traits-object-safe.md) — `Read`/`Write` are the trait-object
  workhorses; object safety is what forces `dyn` signatures in the first place
- [generics-minimize-parameter-assumptions](generics-minimize-parameter-assumptions.md) — an `R: Read` bound is the
  minimal assumption a stream function can make

## Sources

Upstream: <https://github.com/rust-lang/api-guidelines>

- api-guidelines — src/interoperability.md (C-RW-VALUE): the two blanket impls
  `Read for &'a mut R` / `Write for &'a mut W`; generic reader/writer functions
  take `R: Read`, `W: Write` by value so a mut reference can be passed; docs
  should remind users of this; examples `GzDecoder::new`, `GzEncoder::new`,
  `serde_json::from_reader`, `serde_json::to_writer`
