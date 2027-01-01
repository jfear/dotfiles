<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/de-nest-combinator-chains.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Split long combinator chains with named intermediates

> TL;DR: when a combinator chain grows beyond one line, split it into `let`
> bindings with useful names per stage — or rewrite the whole thing as a
> for-loop.

## Use when / avoid when

Use when:

- A chained expression no longer fits on one line — elements-of-rust's rule of
  thumb is to split the chain apart exactly there and "assign useful names to
  the intermediate steps".
- An intermediate stage carries domain meaning (`valid_lines`, `ok_requests`):
  the binding's name says what a lambda only does.
- You "stand back after sparring with the compiler" and find several nested
  combinator chains — the book calls judicious de-nesting much of the art of
  clean Rust.

Avoid when:

- The chain is a line or so of obvious `map`/`filter`/`collect` — naming every
  step adds bindings to scan for no gained meaning.
- The multi-line chain is really an accumulation process: elements-of-rust
  concedes "in many cases, a multi-line combinator chain can be more clearly
  rewritten as a for-loop" — then loop, don't decorate the chain.
- The nesting lives in `match` statements, not combinators — tuple matching and
  early returns are the de-nesting tools for those shapes.

## Idiomatic

```rust,run
fn main() {
    let log = [
        "GET /home 200",
        "GET /admin 403",
        "POST /login 302",
        "broken line",
        "GET /items 200",
    ];

    let well_formed: Vec<&str> = log
        .iter()
        .copied()
        .filter(|line| line.split(' ').count() == 3)
        .collect();

    let ok_requests: Vec<&str> = well_formed
        .iter()
        .copied()
        .filter(|line| line.ends_with(" 200"))
        .collect();

    let paths: Vec<&str> = ok_requests
        .iter()
        .map(|line| line.split(' ').nth(1).unwrap_or_default())
        .collect();

    assert_eq!(paths, ["/home", "/items"]);
    println!("ok paths: {paths:?}");
}
```

Each binding is one line, each name restates the stage's intent, and the type of
every intermediate is visible where it is produced.

## Non-idiomatic

```rust,run
fn main() {
    let log = [
        "GET /home 200",
        "GET /admin 403",
        "POST /login 302",
        "broken line",
        "GET /items 200",
    ];

    let paths: Vec<&str> = log
        .iter()
        .copied()
        .filter(|line| line.split(' ').count() == 3)
        .filter(|line| line.ends_with(" 200"))
        .map(|line| line.split(' ').nth(1).unwrap_or_default())
        .collect();

    assert_eq!(paths, ["/home", "/items"]);
    println!("ok paths: {paths:?}");
}
```

Worse: it computes the same answer in one fluent expression, and the three
domain steps — well-formed lines, successful requests, extracted paths —
disappear into a single `let`. There is no name to point at in review and no
line to breakpoint; a type error surfaces at the `collect()`, not at the stage
that introduced it; and each reader must re-derive what each `filter` is for.
Named intermediates cost materializing each stage (three `Vec`s here instead of
one), which is real but rarely the point — the book's remedy is for readability,
and when a chain is genuinely hot *and* stable, its own escape hatch stands:
rewrite it as a for-loop.

## Related

- [prefer-iterator-adapters-over-loops](prefer-iterator-adapters-over-loops.md) — the same readability argument read
  from the other side: adapters over loops, until the chain strains
- [tuple-match-decision-tables](tuple-match-decision-tables.md) — the sibling de-nesting move when the nesting
  is in `match` statements
- [early-returns](early-returns.md) — the same flattening instinct applied to control flow

## Sources

Upstream: <https://github.com/ferrous-systems/elements-of-rust>

- elements-of-rust — README, "Cleanup → Combating Rightward Pressure → Basics of
  De-nesting": "Split combinator chains apart when they grow beyond one line.
  Assign useful names to the intermediate steps. In many cases, a multi-line
  combinator chain can be more clearly rewritten as a for-loop."; the framing
  that clean Rust is "the judicious application of de-nesting techniques"
  against "several nested combinator chains"
