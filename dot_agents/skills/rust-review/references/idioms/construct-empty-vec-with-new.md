<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/construct-empty-vec-with-new.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Use `Vec::new()` (and `with_capacity` when sized) rather than `vec![]` macros for setup

> TL;DR: bind empty vectors with `Vec::new()` — its docs guarantee no
> allocation, `vec!`'s do not — reserve with `Vec::with_capacity(n)` when the
> count is estimable, and remember `vec![expr; 0]` still evaluates `expr`.

## Use when / avoid when

Use when:

- Declaring a `Vec` that starts empty and fills later: `Vec::new()` states "no
  operation performed yet", and per its docs it allocates nothing — `vec![]`
  reaches for a macro to spell the same thing.
- The resulting size can be reasonably estimated (row count, input length):
  `Vec::with_capacity` avoids reallocations while the vector fills.
- A style guide is the contract: rust-analyzer bans `vec![]` outright for
  uniformity.

Avoid when:

- You are actually *initializing with elements* — `vec![x]` or `vec![0; n]` with
  non-zero `n` is what the macro is for.
- Tempted by `vec![expr; 0]` to mean "empty": `expr` is still evaluated and
  immediately dropped (verified on rustc 1.101 below), a side effect the reader
  cannot see from the empty result.

## Idiomatic

```rust,run
fn main() {
    // No size estimate yet: Vec::new() guarantees no allocation.
    let mut log: Vec<String> = Vec::new();
    log.push("first".to_string());

    // Count known up front: one allocation, no reallocation while filling.
    let names = ["ada", "grace", "alan"];
    let mut parsed: Vec<u32> = Vec::with_capacity(names.len());
    for name in names {
        parsed.push(name.len() as u32);
    }
    assert_eq!(parsed, [3, 5, 4]);
    assert_eq!(parsed.capacity(), 3);

    // The trap: a zero-length vec! still evaluates (and then drops) its expr.
    let mut calls = 0;
    let items: Vec<u32> = vec![{ calls += 1; 7 }; 0];
    assert_eq!(calls, 1);
    assert!(items.is_empty());

    println!("Vec::new + with_capacity; the vec![expr; 0] trap ran {calls} time");
}
```

## Non-idiomatic

```rust
fn main() {
    // Macro-spelled Vec::new(): compiles, but says less and buys nothing.
    let mut log: Vec<String> = vec![];
    log.push("first".to_string());

    // Filling to a known count with no reserved capacity: reallocations
    // during growth, even though names.len() was known at declaration.
    let names = ["ada", "grace", "alan"];
    let mut parsed: Vec<u32> = vec![];
    for name in names {
        parsed.push(name.len() as u32);
    }

    assert_eq!(parsed, [3, 5, 4]);
    assert!(!log.is_empty());
    println!("{} entries, built by growing on demand", parsed.len());
}
```

Worse: `vec![]` is a macro call spelling exactly what `Vec::new()` spells —
rust-analyzer calls the rule "uniformity, strength reduction" (a macro call
reduced to the plain call it stands for) — and unlike `Vec::new`, the `vec!`
docs carry no no-allocation guarantee. Reaching for the macro in setup also
normalizes `vec![expr; 0]`, which looks like "empty" but still evaluates and
drops `expr`. Skipping `with_capacity` where the count is known is the same
rule's other half: the vector reallocates and copies while filling, work the
declaration already knew how to avoid.

## Related

- [scope-mut-to-construction](scope-mut-to-construction.md) — same chapter, same instinct: choose the
  construction spelling that makes each line's intent provable
- [minimal-type-annotations](minimal-type-annotations.md) — `Vec::new()` pushes the element type into the
  `let` annotation, exactly where that rule prefers annotations to live

## Sources

Upstream: <https://github.com/canonical/rust-best-practices> ,
<https://github.com/rust-lang/rust-analyzer>

- rust-best-practices — site/src/code-discipline.md, "Empty `Vec` construction":
  three options `vec![]` / `Vec::new()` / `Vec::with_capacity(_)`; prefer
  `with_capacity` when the size can be reasonably estimated, as it avoids
  unnecessary reallocations; use `Vec::new()` for a zero-sized `Vec` because its
  docs guarantee no allocations "but those for `vec!` do not"; `vec![expr; n]`
  with zero `n` still evaluates and drops `expr`
- rust-analyzer — docs/book/src/contributing/style.md: "Use `Vec::new` rather
  than `vec![]`", rationale "uniformity, strength reduction"
