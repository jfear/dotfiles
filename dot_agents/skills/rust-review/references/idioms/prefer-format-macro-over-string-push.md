<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/prefer-format-macro-over-string-push.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Build strings with `format!` unless pre-sized pushing is measurably needed

> TL;DR: one `format!` with the shape written inline beats a chain of `push_str`
> calls for the same output; reach for `push` into a pre-sized (or reused)
> `String` only where measurement says the allocation matters.

## Use when / avoid when

Use `format!` when:

- You are building a display string from a mix of literals and values — the
  rust-unofficial patterns chapter's `say_hello` case — or from numbers, where
  the format spec (padding, precision) is what you are really expressing.
- The output shape should be reviewable at a glance: a format string states the
  whole result in one expression instead of leaving it implicit in a sequence of
  appends.

Avoid `format!` (push instead) when:

- A hot loop appends many pieces to one string and you have measured the
  difference: pushes into a `String` pre-allocated with `with_capacity` are the
  chapter's own efficiency carve-out, and `write!(&mut s, …)` into an existing
  sink skips the fresh allocation per piece.
- The string grows as data arrives (streaming input, an accumulator reused per
  call): the pieces do not all exist when construction starts, so there is no
  single expression to write.

## Idiomatic

```rust
// The chapter's example: a mix of literal and non-literal strings.
fn say_hello(name: &str) -> String {
    format!("Hello {name}!")
}

// Numbers and padding ride inline — the shape the push chain below
// reconstructs by hand is just stated here.
fn badge(city: &str, year: u32) -> String {
    format!("{city} {year:04}")
}

fn main() {
    // The asserts pin behavior: `format!` is not merely shorter here,
    // it produces byte-identical output to the push version.
    assert_eq!(say_hello("Rustacean"), "Hello Rustacean!");
    assert_eq!(badge("Oslo", 26), "Oslo 0026");
    println!("{}", say_hello("Rustacean"));
}
```

## Non-idiomatic

```rust
// Same two strings assembled piece by piece. Legal, correct — and five
// statements say what one expression said.
fn say_hello(name: &str) -> String {
    let mut result = String::with_capacity("Hello ".len() + name.len() + 1);
    result.push_str("Hello ");
    result.push_str(name);
    result.push('!');
    result
}

fn badge(city: &str, year: u32) -> String {
    let mut result = String::new();
    result.push_str(city);
    result.push(' ');
    // Zero-padding by hand: the format spec is now code you own, and a
    // place bugs can live.
    let digits = year.to_string();
    for _ in digits.len()..4 {
        result.push('0');
    }
    result.push_str(&digits);
    result
}

fn main() {
    // Byte-identical output to the `format!` version: the whole trade is
    // legibility, not behavior.
    assert_eq!(say_hello("Rustacean"), "Hello Rustacean!");
    assert_eq!(badge("Oslo", 26), "Oslo 0026");
    println!("{}", say_hello("Rustacean"));
}
```

Worse: the shape of the result is smeared across the append sequence, so the
reader has to simulate it instead of reading it, and every format detail —
zero-padding above — becomes hand-written code to maintain instead of a spec
inside the string. The chapter's verdict is exactly this trade: `format!` is
"usually the most succinct and readable way to combine strings", while pushes
"are usually the most efficient … especially if the string has been
pre-allocated to the expected size". The `+` operator is the chapter's third
option and rarely wins: it moves its left operand (the chain must start from an
owned `String`), and it reads worse than either. Note the honest carve-out —
pre-sized pushing is the escape hatch, but it has to be earned by measurement,
not by habit; in this pair the `with_capacity` version buys nothing a profiler
would reward and costs a reviewer four lines per string.

## Related

- [prefer-iterator-adapters-over-loops](prefer-iterator-adapters-over-loops.md) — the same intent-over-mechanism move:
  one expression naming the result instead of the loop that assembles it
- [avoid-intermediate-collections](avoid-intermediate-collections.md) — the mirror trade: clarity first, with a
  measured escape hatch for the hot path
- [benchmark-data-structure-choices](benchmark-data-structure-choices.md) — what earns the escape hatch: one
  candidate per bench, production sizes, and the result actually consumed
- [let-callers-own-allocations](let-callers-own-allocations.md) — when pushing earns its keep, buffer
  ownership becomes a signature decision; that note decides who holds it

## Sources

Upstream: <https://github.com/rust-unofficial/patterns>

- patterns — src/idioms/concat-format.md: `say_hello` with the manual
  `push`/`push_str` chain commented out beside `format!("Hello {name}!")`;
  "using `format!` is usually the most succinct and readable way to combine
  strings"; the drawback that pushes on a pre-allocated `String` are "usually
  the most efficient"; `+` listed as the manual alternative
