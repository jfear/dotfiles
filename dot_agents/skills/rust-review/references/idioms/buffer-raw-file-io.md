<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/buffer-raw-file-io.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Wrap raw `File` I/O in `BufReader`/`BufWriter`

> TL;DR: a bare `File` makes one syscall per `read` and per `write` — wrap reads
> in `BufReader` and writes in `BufWriter` so the kernel moves blocks, not
> crumbs; the wrapper is also the only path to `.lines()`.

## Use when / avoid when

Use when:

- You open a file with `File::open`/`File::create` and touch it in pieces
  smaller than a buffer: lines, log records, token scans on the read side; a
  `writeln!`/`write!` loop on the write side.
- You want `BufRead` ergonomics — `lines`, `read_line`, `fill_buf`: `File` does
  not implement `BufRead`, so `BufReader::new(f)` is the only way to get them at
  all.
- You are reviewing ported microbenchmarks or freshly generated file code and
  see `read(&mut [0u8; 1])`-shaped loops against a `File`.

Avoid when:

- The whole file is pulled in one call (`fs::read`, `fs::read_to_string`, a
  single large `read_to_end`): one big transfer is already efficient, and a
  buffer in the middle just adds a copy.
- A measurement (see [benchmark-data-structure-choices](benchmark-data-structure-choices.md)) shows the access
  pattern is large random reads at explicit offsets, where you already control
  transfer sizes and buffering earns nothing.

## Idiomatic

```rust
use std::fs::{self, File};
use std::io::{BufRead, BufReader, BufWriter, Write};

fn main() -> std::io::Result<()> {
    // Unique name in the OS temp dir; the pid keeps concurrent runs apart.
    let path = std::env::temp_dir().join(format!("rust-idioms-buffered-{}.txt", std::process::id()));

    // Write side: BufWriter accumulates the small writeln! calls and hands
    // the kernel large chunks.
    let file = File::create(&path)?;
    let mut writer = BufWriter::new(file);
    for n in 0..1_000u32 {
        writeln!(writer, "line {n}")?;
    }
    // Flush explicitly. Drop would also flush, but Drop cannot report the
    // error (destructors-never-fail-or-block).
    writer.flush()?;

    // Read side: BufReader refills its buffer with one read(2) per chunk and
    // owns the `lines()` iterator File alone does not have.
    let file = File::open(&path)?;
    let reader = BufReader::new(file);
    let lines: Vec<String> = reader.lines().collect::<std::io::Result<_>>()?;
    assert_eq!(lines.len(), 1_000);
    assert_eq!(lines[0], "line 0");
    assert_eq!(lines[999], "line 999");

    // Second read path: read_line straight from the buffer, no manual byte
    // looping.
    let mut first = String::new();
    let mut reader = BufReader::new(File::open(&path)?);
    reader.read_line(&mut first)?;
    assert_eq!(first, "line 0\n");

    fs::remove_file(&path)?;
    println!("1_000 lines round-tripped through BufWriter + BufReader");
    Ok(())
}
```

## Non-idiomatic

```rust
use std::fs::{self, File};
use std::io::{Read, Write};

fn main() -> std::io::Result<()> {
    let path = std::env::temp_dir().join(format!("rust-idioms-unbuffered-{}.txt", std::process::id()));

    // Every writeln! goes straight to the kernel: one write(2) per line.
    let mut file = File::create(&path)?;
    for n in 0..1_000u32 {
        writeln!(file, "line {n}")?;
    }
    file.flush()?;

    // Reading it back needs a byte loop, because File is not BufRead and has
    // no lines(): one read(2) syscall per single byte.
    let mut file = File::open(&path)?;
    let mut lines: Vec<String> = Vec::new();
    let mut byte = [0u8; 1];
    let mut current = String::new();
    while file.read(&mut byte)? != 0 {
        if byte[0] == b'\n' {
            lines.push(std::mem::take(&mut current));
        } else {
            current.push(byte[0] as char);
        }
    }
    if !current.is_empty() {
        lines.push(current);
    }
    assert_eq!(lines.len(), 1_000);
    assert_eq!(lines[999], "line 999");

    fs::remove_file(&path)?;
    println!("1_000 lines recovered with one read(2) per byte");
    Ok(())
}
```

Worse: the answers agree and the costs do not. The unbuffered version pays a
syscall for every line written and for every byte read — crossing into the
kernel and back costs more than the crumbs of payload it carries, roughly a
thousand writes and thousands of reads for a few kilobytes. `BufWriter`
amortizes to one `write(2)` per filled buffer (8 KiB by default) and `BufReader`
to one `read(2)` per refill, satisfying everything in between from memory. The
cheats-sheet flags this as its hot, do-it-today performance lever: the
**Buffered I/O** row reads "Raw `File` I/O highly inefficient w/o buffering",
rated *boost* (massive, >2x) and *simple* (easy even after-the-fact). Note also
the byte loop exists only because `File` alone lacks `lines()` — buffering buys
the readable API for free. One discipline comes with the wrapper: a
`BufWriter`'s pending bytes are invisible to a reader of the file until they
leave the buffer, and while its `Drop` does try to flush, a failure in `Drop` is
lost — keep the explicit `flush()` (that trade-off is
[destructors-never-fail-or-block](destructors-never-fail-or-block.md)).

## Related

- [destructors-never-fail-or-block](destructors-never-fail-or-block.md) — `BufWriter` is the rule's type case:
  `Drop` flushes but cannot report failure, hence the explicit `flush()`
- [pass-read-write-by-value](pass-read-write-by-value.md) — the boundary where the wrapper gets chosen;
  generic reader/writer parameters receive the already-wrapped source
- [benchmark-data-structure-choices](benchmark-data-structure-choices.md) — buffered versus unbuffered is a
  measured design lever, not folklore
- [error-result-at-root](error-result-at-root.md) — wrapping changes syscalls, not error handling:
  every buffered read and flush still returns `io::Result`

## Sources

Upstream: <https://github.com/ralfbiedert/cheats.rs>

- cheats.rs — content/\_index.md § Performance Tips (`#performance-tips`): the
  **Buffered I/O** row, marked *hot* and rated *boost* + *simple* — "Raw `File`
  I/O highly inefficient w/o buffering" — linking std's "BufReader and
  BufWriter" module overview; the table legend defines *boost* as "often come
  with a massive (> 2x) performance boost" and *simple* as "easy to implement
  even after-the-fact"
