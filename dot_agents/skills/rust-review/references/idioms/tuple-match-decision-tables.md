<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/tuple-match-decision-tables.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Encode decision tables with `match (a, b)`, not nested matches

> TL;DR: when the answer depends on two values at once, match the tuple — every
> combination becomes one readable arm; nesting buries the table in indentation.

## Use when / avoid when

Use when:

- The result depends on a *combination* of two (or three) independent values,
  and the inner `match` is repeated under every arm of the outer one — the
  nesting is telling you the match is really on the pair.
- Validating a flag pair from argument parsing (`--bin`/`--lib`): the small grid
  of combinations *is* the spec, and tuple arms read as that truth table,
  including a `(_, false)` default arm for the remainder.
- Unpacking two `Option`s whose presence/absence cases all differ — the flat
  `(Some(a), Some(b))` / `(Some(a), None)` / … table replaces match-inside-
  match.

Avoid when:

- Only one value drives the decision — a plain `match`, or `if let` with a
  fallback, is smaller; wrapping it in a one-element tuple adds noise.
- The checks are a linear sequence of guards, not a combination grid — early
  `if` returns read better than an arm-per-permutation match.

## Idiomatic

```rust,run
#[derive(Debug, PartialEq)]
enum NewProjectKind {
    Bin,
    Lib,
}

fn decide(wants_bin: bool, wants_lib: bool) -> Result<NewProjectKind, String> {
    match (wants_bin, wants_lib) {
        (true, true) => Err("can't specify both lib and binary outputs".to_string()),
        (false, true) => Ok(NewProjectKind::Lib),
        // default to bin
        (_, false) => Ok(NewProjectKind::Bin),
    }
}

fn main() {
    assert_eq!(decide(true, true).err().unwrap(), "can't specify both lib and binary outputs");
    assert_eq!(decide(false, true), Ok(NewProjectKind::Lib));
    assert_eq!(decide(true, false), Ok(NewProjectKind::Bin));
    assert_eq!(decide(false, false), Ok(NewProjectKind::Bin));
    println!("one arm per combination; the table is the function");
}
```

Each row states its whole condition and its whole answer on one line, and the
`(_, false)` arm collapses the two bin-default rows exactly as the source's
`cargo new` example does. The same flattening applies to the source's `Option`
pair: a match-inside-a-match over `a` and `b` becomes one four-arm
`match (a, b) { (Some(a), Some(b)) => … }` table.

## Non-idiomatic

```rust,run
#[derive(Debug, PartialEq)]
enum NewProjectKind {
    Bin,
    Lib,
}

fn decide(wants_bin: bool, wants_lib: bool) -> Result<NewProjectKind, String> {
    match wants_bin {
        true => match wants_lib {
            true => Err("can't specify both lib and binary outputs".to_string()),
            false => Ok(NewProjectKind::Bin),
        },
        false => match wants_lib {
            true => Ok(NewProjectKind::Lib),
            false => Ok(NewProjectKind::Bin),
        },
    }
}

fn main() {
    assert_eq!(decide(true, true).err().unwrap(), "can't specify both lib and binary outputs");
    assert_eq!(decide(false, true), Ok(NewProjectKind::Lib));
    assert_eq!(decide(true, false), Ok(NewProjectKind::Bin));
    assert_eq!(decide(false, false), Ok(NewProjectKind::Bin));
    println!("same function; the grid is now geometry, not text");
}
```

Worse: the same function, but the table no longer reads as a table. The inner
`match wants_lib` is written twice, `Ok(NewProjectKind::Bin)` appears in two
leaves, and a reviewer must cross-check the branches to see that the
combinations agree — work that the flat version deletes. Add a third flag and
the nesting doubles again while the tuple version just grows each arm by one
component. This is the source's "Combating Rightward Pressure" move: match the
full complex type instead of nesting matches.

## Related

- [match-exhaustively-on-internal-enums](match-exhaustively-on-internal-enums.md) — the tuple match inherits the
  tripwire: drop a `(None, None)` row without a wildcard and the compiler counts
  it for you
- [match-over-if-let-else](match-over-if-let-else.md) — check first that you aren't matching one value
  with a fallback; that is `if let`, not a tuple
- [de-nest-combinator-chains](de-nest-combinator-chains.md) — the same de-nesting instinct aimed at iterator
  chains instead of match arms
- [early-returns](early-returns.md) — the shape for sequential guard checks, where a combination
  table would be the wrong instrument

## Sources

Upstream: <https://github.com/ferrous-systems/elements-of-rust>

- elements-of-rust — README, "Tuple Matching" (under "Combating Rightward
  Pressure"): nested `match` over two `Option`s flattened to
  `match (a, b) { (Some(a), Some(b)) => … }`; "matching on tuples of booleans
  can be used to encode decision tables", shown on `cargo new`'s `--bin`/
  `--lib` conflict with a `(_, false)` default arm
