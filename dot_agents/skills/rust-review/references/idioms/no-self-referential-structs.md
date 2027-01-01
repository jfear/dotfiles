<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/no-self-referential-structs.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Do not store borrowed fields pointing into data the same struct owns

> TL;DR: a struct that owns a buffer and also holds a reference (or a `Cursor`,
> a byte-slice reader) into it is self-referential and will not compile; store
> indices or owned slices instead.

## Use when / avoid when

Avoid when:

- A struct would need a lifetime parameter whose borrow source is a field of the
  very same struct — the borrow checker rejects this by design, since moving the
  struct invalidates the internal pointer.
- You reach for `Box::leak`, raw pointers, or `unsafe` transmute to "make the
  borrow `'static`" just to keep an internal view alive.

Use instead:

- The struct owns its data and stores offsets or lengths, re-slicing on demand —
  `&self.data[start..end]` at the point of use.
- Extract the sub-slice into its own owned value (`to_vec()`) at construction,
  if callers need a standalone reader.

## Idiomatic

```rust
use std::io::{Cursor, Read};

struct BlockReader {
    block_reader: Cursor<Vec<u8>>,
}

impl Read for BlockReader {
    fn read(&mut self, buf: &mut [u8]) -> std::io::Result<usize> {
        self.block_reader.read(buf)
    }
}

fn new_block_reader(message: Vec<u8>, pos: usize, count: usize) -> BlockReader {
    let block = message[pos..(pos + count)].to_vec();
    BlockReader {
        block_reader: Cursor::new(block),
    }
}

fn main() -> std::io::Result<()> {
    let mut reader = new_block_reader(vec![7u8; 64], 8, 16);
    let mut buf = [0u8; 16];
    reader.read_exact(&mut buf)?;
    assert!(buf.iter().all(|&b| b == 7));
    println!("read a self-owned 16-byte block");
    Ok(())
}
```

`BlockReader` owns every byte it reads: no lifetime parameter, no borrowed
field, so the struct is free to move and return from functions.

## Non-idiomatic

```rust,ignore
// fails: cannot return value referencing function parameter `message`
use std::io::{Cursor, Read};

struct BlockReader<'a> {
    message: Vec<u8>,
    block_reader: Cursor<&'a [u8]>,
}

impl Read for BlockReader<'_> {
    fn read(&mut self, buf: &mut [u8]) -> std::io::Result<usize> {
        self.block_reader.read(buf)
    }
}

fn new_block_reader(message: Vec<u8>, pos: usize, count: usize) -> BlockReader<'static> {
    let slice = &message[pos..(pos + count)];
    BlockReader {
        message,
        block_reader: Cursor::new(slice),
    }
}

fn main() {
    let reader = new_block_reader(vec![0u8; 64], 0, 16);
    println!("{}", reader.message.len());
}
```

Worse (not merely legal — this *cannot compile*): `block_reader` borrows a slice
of `message` while `message` moves into the same struct, so the borrow would
have to outlive the value that owns it. The compiler reports E0515 ("cannot
return value referencing function parameter") and E0505 ("cannot move out of
`message` because it is borrowed"). Self-referential structs are
unsound-by-construction in safe Rust because moving the struct would leave the
internal pointer dangling; the fix is to delete the borrowed field and own the
bytes.

## Related

- [reserve-deref-for-smart-pointers](reserve-deref-for-smart-pointers.md) — the other way structs fake borrowing:
  coercion via `Deref` abuse
- [phase-split-read-write-borrows](phase-split-read-write-borrows.md) — restructuring around the borrow checker
  instead of fighting it, same instinct inside one method
- [no-raw-pointer-caching](no-raw-pointer-caching.md) — the same failure made unsound: a view kept alive
  past the bytes it points into

## Sources

Upstream:
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- Design-Patterns-and-Best-Practices-in-Rust — ch1/block_finder.rs: the
  `BlockReader` with `message: Vec<u8>` plus `Cursor<&'a [u8]>` into it is the
  book's worked example of a self-referential struct
