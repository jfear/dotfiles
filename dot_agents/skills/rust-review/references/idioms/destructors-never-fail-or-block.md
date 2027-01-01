<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/destructors-never-fail-or-block.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Destructors never fail or block; expose `close()`/`flush()` returning `Result`, log and swallow in `Drop`

> TL;DR: `Drop` cannot return `Result`, and a panic inside it while unwinding
> aborts the process, so a resource-owning type must offer a `close()` that
> returns its teardown errors; `Drop` is the last resort that logs and swallows.

## Use when / avoid when

Use when:

- Your type buffers or holds a resource whose real teardown can fail — file,
  socket, database handle — and losing the final flush silently would corrupt or
  truncate data.
- Teardown can block (draining a network queue, waiting on a peer): the API
  guidelines' blocking rule (C-DTOR-BLOCK) asks for a separate method that does
  the blocking work, leaving `Drop` an infallible, nonblocking formality.
- A caller needs a checkpoint to retry teardown — only a `Result`-returning
  `close()` gives failure back as a value it can act on.

Avoid when:

- Teardown is genuinely infallible (dropping owned `Vec`s, closing a `Cursor`):
  the plain `Drop` is the whole design, no `close()` needed.
- Tempted to treat the `Drop` fallback as optional because callers never skip
  `close()` — it is still required; what you may skip is only the promise that
  errors surface without it (they will not).

## Idiomatic

```rust
#[derive(Debug)]
struct FlushError(&'static str);

impl std::fmt::Display for FlushError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "cannot flush to sink: {}", self.0)
    }
}

struct BufWriter<'sink> {
    sink: &'sink mut Vec<u8>,
    buffer: Vec<u8>,
    sink_full: bool,
}

impl BufWriter<'_> {
    fn write_line(&mut self, line: &str) {
        self.buffer.extend_from_slice(line.as_bytes());
    }

    // The explicit teardown checkpoint: failures leave the buffer intact and
    // come back as a value the caller can retry on.
    fn close(&mut self) -> Result<(), FlushError> {
        if self.sink_full {
            return Err(FlushError("sink reports no space left"));
        }
        self.sink.extend_from_slice(&self.buffer);
        self.buffer.clear();
        Ok(())
    }
}

impl Drop for BufWriter<'_> {
    fn drop(&mut self) {
        // Drop cannot return a Result: do the teardown, log, and swallow.
        if let Err(err) = self.close() {
            eprintln!("internal error: dropped writer still needed a flush: {err}");
        }
    }
}

fn main() {
    // Teardown succeeds: close() is the caller's observable checkpoint.
    let mut disk = Vec::new();
    {
        let mut writer =
            BufWriter { sink: &mut disk, buffer: Vec::new(), sink_full: false };
        writer.write_line("alpha");
        writer.close().expect("sink has space");
        drop(writer);
        assert_eq!(String::from_utf8_lossy(&disk), "alpha");
    }

    // Teardown fails: the error is a value, so the caller fixes the condition
    // and closes again instead of losing the bytes.
    let mut disk = Vec::new();
    {
        let mut writer =
            BufWriter { sink: &mut disk, buffer: Vec::new(), sink_full: true };
        writer.write_line("beta");
        let err = writer.close().expect_err("full sink refuses the flush");
        assert!(err.to_string().contains("no space left"));
        writer.sink_full = false;
        writer.close().expect("space was made");
        drop(writer);
        assert_eq!(String::from_utf8_lossy(&disk), "beta");
    }

    // No close(): Drop is the last-resort path — it logs and swallows, and
    // the caller has no channel that says "gamma never landed".
    let mut silent = Vec::new();
    {
        let mut writer =
            BufWriter { sink: &mut silent, buffer: Vec::new(), sink_full: true };
        writer.write_line("gamma");
    }
    assert!(silent.is_empty());
    println!("close() is where teardown errors surface; Drop only logs");
}
```

## Non-idiomatic

```rust
struct LoudWriter<'sink> {
    sink: &'sink mut Vec<u8>,
    buffer: Vec<u8>,
    sink_full: bool,
}

impl LoudWriter<'_> {
    fn write_line(&mut self, line: &str) {
        self.buffer.extend_from_slice(line.as_bytes());
    }

    fn flush_to_sink(&mut self) -> Result<(), std::io::Error> {
        if self.sink_full {
            return Err(std::io::Error::other("sink reports no space left"));
        }
        self.sink.extend_from_slice(&self.buffer);
        self.buffer.clear();
        Ok(())
    }
}

impl Drop for LoudWriter<'_> {
    fn drop(&mut self) {
        // Legal, and a loaded weapon: a teardown failure panics here, and
        // Drop has no channel to report it as anything but a panic.
        self.flush_to_sink().unwrap();
    }
}

fn main() {
    let mut disk = Vec::new();
    {
        let mut writer =
            LoudWriter { sink: &mut disk, buffer: Vec::new(), sink_full: true };
        writer.write_line("beta");
        // Normal scope exit: Drop unwraps the failed flush and panics. If a
        // panic were already unwinding, this second one aborts the process
        // with no further destructors run.
    }
    println!("unreachable when the sink was full");
}
```

Worse: the failure mode is inverted — a routine scope exit turns a recoverable
I/O condition into a panic. The API guidelines' C-DTOR-FAIL rule gives precisely
this reason: "destructors are executed while panicking, and in that context a
failing destructor causes the program to abort," so an `unwrap()`/`panic!` in
`Drop` converts any in-flight panic into a hard abort with the remaining
destructors skipped. And even the non-panicking alternative — ignoring or merely
logging the flush inside `Drop`, as the idiomatic block does — gives the caller
no signal at all. That is the guidelines' actual prescription: "provide a
separate method for checking for clean teardown, e.g. a `close` method, that
returns a `Result`"; the `Drop` impl only tears down when `close` was never
called, ignoring or logging. C-DTOR-BLOCK adds the blocking twin: destructors
should not block (e.g., a synchronous network flush with retries), so the
preparatory method should absorb that work too.

## Related

- [panic-only-unrecoverable](panic-only-unrecoverable.md) — a failing flush is not a programmer bug, so
  panicking on it in `Drop` violates the panic policy at its worst location
- [propagate-errors-with-question-mark](propagate-errors-with-question-mark.md) — how a caller threads `close()`'s
  `Result` up instead of swallowing it
- [release-resources-in-drop](release-resources-in-drop.md) — the RAII guard whose `Drop` is the release
  path; this note constrains what that `Drop` may do
- [error-result-at-root](error-result-at-root.md) — the binary's root where `close()`'s error finally
  gets reported

## Sources

Upstream: <https://github.com/rust-lang/api-guidelines>

- api-guidelines — src/dependability.md (C-DTOR-FAIL): "Destructors never fail"
  — a failing destructor while panicking causes abort; provide a `close` method
  returning `Result`, and when it is not called the `Drop` impl does the
  teardown and ignores or logs/trace errors it produces
- api-guidelines — src/dependability.md (C-DTOR-BLOCK): "Destructors that may
  block have alternatives" — destructors should not invoke blocking operations;
  provide a separate method preparing an infallible, nonblocking teardown
