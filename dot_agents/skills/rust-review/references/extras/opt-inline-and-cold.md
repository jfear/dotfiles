# Inline the small hot wrapper, move the error path out and mark it cold

> TL;DR: `#[inline]` makes a small hot fn's body visible cross-crate
> without LTO; `#[inline(always)]` only where a profiler proved it;
> `#[cold]` + `#[inline(never)]` keeps error paths out of hot cache.

## Use when / avoid when

Use when:

- A tiny accessor or predicate is called across the crate boundary:
  without `#[inline]` its body is invisible to the caller's LLVM.
- Error construction formats or allocates: extract it to a
  `#[cold] #[inline(never)]` fn so the hot path keeps its registers.

Avoid when:

- There is no profile — `#[inline(always)]` overrides a cost model
  that usually beats intuition; cite the measurement per
  [perf-profile-before-optimizing](perf-profile-before-optimizing.md).
- The function is large or does I/O: inlining bloats every call site.

| Attribute | Compiler reads it as | Reach for it when |
|---|---|---|
| none | decide by cost model | default, same-crate code |
| `#[inline]` | strong hint | small hot fn, cross-crate without LTO |
| `#[inline(always)]` | ignore the cost model | profiler-justified inner loop only |
| `#[cold]` + `#[inline(never)]` | rarely run, keep out | error/panic/log construction |

## Idiomatic

```rust
struct EmptyInput {
    context: String,
}

// Small, hot, exported: visible to the caller's LLVM without LTO.
#[inline]
pub fn is_digit(b: u8) -> bool {
    b.is_ascii_digit()
}

pub fn first_word_len(data: &[u8]) -> Result<usize, EmptyInput> {
    if data.is_empty() {
        return Err(empty_error());
    }
    Ok(data.iter().take_while(|b| !b.is_ascii_whitespace()).count())
}

// Failure leaves the hot path entirely: no format!, no allocation.
#[cold]
#[inline(never)]
fn empty_error() -> EmptyInput {
    EmptyInput {
        context: "expected at least one byte".to_string(),
    }
}
```

## Non-idiomatic

```rust
// Force-inlined with no measurement behind it, and not a small fn.
#[inline(always)]
pub fn summarize(data: &[i32]) -> String {
    let mut out = String::new();
    for chunk in data.chunks(64) {
        let sum: i64 = chunk.iter().map(|&v| i64::from(v)).sum();
        out.push_str(&format!("{sum}\n"));
    }
    out
}
```

Worse: `#[inline(always)]` duplicates a loop-plus-`format!` body at
every call site — bloat, i-cache pressure, sometimes measured
slowdowns; verify with `cargo asm`, not the attribute. The mirror
mistake is building that message inside the hot fn on the error branch:
even calls that never fail carry its `format!` and allocation through
the cache.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rules `opt-inline-small`,
  `opt-inline-always-rare`, `opt-inline-never-cold` — https://github.com/leonardomso/rust-skills
- Rust Reference, codegen attributes — https://doc.rust-lang.org/reference/attributes/codegen.html
