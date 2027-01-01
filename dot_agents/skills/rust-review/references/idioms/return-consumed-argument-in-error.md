<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/return-consumed-argument-in-error.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Return a consumed argument inside the error of a fallible function so the caller can retry

> TL;DR: when a fallible `fn` takes an argument by value, failures must hand it
> back (`Err(SendError(value))`) — otherwise the caller's only way to retry is
> cloning on every call.

## Use when / avoid when

Use when:

- A `fn` moves an argument in and its failure is transient or recoverable —
  queue full, temporary I/O fault — so retrying with *the same value* is the
  expected recovery.
- The argument is expensive to clone (`String`, `Vec`, a parsed document), and a
  retry loop would otherwise pay `clone()` per attempt.
- You want the error to stay useful: the rejected value inside it can be
  inspected, logged, or routed to a fallback.

Avoid when:

- The function borrows (`&T` / `&mut T`) instead of consuming — the caller kept
  the value already; returning it back is noise.
- Failure is terminal for that value (validation rejects its content), so no
  caller could use it again; returning it just enlarges the error type for a
  payload nobody reads.
- The value is `Copy` or trivially cheap — the simpler `Err(Reason)` wins.

## Idiomatic

```rust
#[derive(Debug)]
struct SendError(String);

struct Channel {
    capacity: usize,
    used: usize,
}

impl Channel {
    fn send(&mut self, value: String) -> Result<(), SendError> {
        if self.used + value.len() > self.capacity {
            // The move does not have to mean the loss: the rejected bytes
            // ride back out inside the error.
            return Err(SendError(value));
        }
        self.used += value.len();
        println!("accepted {} bytes", value.len());
        Ok(())
    }

    fn drain(&mut self) {
        self.used = 0;
    }
}

fn main() {
    // 32 bytes already in flight, so the 39-byte payload does not fit yet.
    let mut channel = Channel { capacity: 64, used: 32 };
    let mut payload = String::from("a payload larger than the free capacity");
    let payload_len = payload.len();
    let mut sent = false;
    for _ in 0..2 {
        payload = match channel.send(payload) {
            Ok(()) => {
                sent = true;
                break;
            }
            Err(SendError(value)) => {
                println!("rejected; sender kept the bytes, draining to retry");
                channel.drain();
                value
            }
        };
    }
    assert!(sent);
    assert_eq!(channel.used, payload_len);
}
```

## Non-idiomatic

```rust
#[derive(Debug)]
struct SendError;

struct Channel {
    capacity: usize,
    used: usize,
}

impl Channel {
    fn send(&mut self, value: String) -> Result<(), SendError> {
        if self.used + value.len() > self.capacity {
            // The value is consumed and gone: the error carries only blame.
            return Err(SendError);
        }
        self.used += value.len();
        println!("accepted {} bytes", value.len());
        Ok(())
    }

    fn drain(&mut self) {
        self.used = 0;
    }
}

fn main() {
    // 32 bytes already in flight, so the 39-byte payload does not fit yet.
    let mut channel = Channel { capacity: 64, used: 32 };
    let payload = String::from("a payload larger than the free capacity");
    let mut sent = false;
    for attempt in 0..2 {
        match channel.send(payload.clone()) {
            Ok(()) => {
                sent = true;
                break;
            }
            Err(_) => {
                println!("attempt {}: value lost, cloning it back", attempt + 1);
                channel.drain();
            }
        }
    }
    assert!(sent);
    assert_eq!(channel.used, payload.len());
}
```

Worse: because the error type dropped the value with it, the caller must
`payload.clone()` *before every attempt* — an allocation and full copy per retry
even though on success the clone is pure waste — and the rejected value can
never be inspected or re-routed, only conjured again from the original. The
Community Patterns book's motivation is exactly this: "you are forced to clone
it on every call, which is not very efficient," and its stated costs are mild —
"slightly more complex error types." The standard library uses the idiom itself:
`String::from_utf8` returns `FromUtf8Error`, from which `into_bytes()` recovers
the original vector.

## Related

- [propagate-errors-with-question-mark](propagate-errors-with-question-mark.md) — `?` propagates the payload-bearing
  error untouched; the idiom composes with it because the value rides inside the
  `Err`
- [avoid-stringly-typed-errors](avoid-stringly-typed-errors.md) — the returned argument is a typed payload,
  the same argument against flattening errors to text
- [domain-error-enum-per-crate](domain-error-enum-per-crate.md) — where such payload-carrying variants
  collect: the crate's error enum

## Sources

Upstream: <https://github.com/rust-unofficial/patterns>

- patterns — src/idioms/return-consumed-arg-on-error.md: the rule ("If a
  fallible function consumes (moves) an argument, return that argument back
  inside an error"), the `SendError(String)` retry example, and the
  `String::from_utf8`/`into_bytes` precedent from the Motivation section
