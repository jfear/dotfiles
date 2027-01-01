<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/destructure-tuples-not-index.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Destructure tuples into named bindings, not `.0`/`.1` chains

> TL;DR: unpack a tuple once with `let (x1, y1) = point;` — a
> `point2.1 - point1.1` chain hides what each slot means, and swapping two
> same-typed slots still compiles.

## Use when / avoid when

Avoid when:

- A function body scatters `t.0`, `t.1`, `t.2` through its expressions — every
  index makes the reader recompute which slot is which, and the tuple's type is
  the only place the meaning lives.
- Same-typed fields flow through one expression (two `f64` coordinates, two
  `String` ids) — transposing `.0` and `.1` is a silent logic bug with a clean
  build.

Use instead:

- One destructuring `let` at the top of the function, names chosen for the
  domain — the names give review the same hook that struct field access would.
- Single-field tuple structs (newtypes) are the source's explicit exception:
  `value.0` there is conventional, and naming the one slot adds no information.

## Idiomatic

```rust,run
struct Line {
    gradient: f64,
    y_intercept: f64,
}

fn line_through(point1: (f64, f64), point2: (f64, f64)) -> Line {
    let (x1, y1) = point1;
    let (x2, y2) = point2;
    let gradient = (y2 - y1) / (x2 - x1);
    let y_intercept = y1 - gradient * x1;
    Line {
        gradient,
        y_intercept,
    }
}

fn main() {
    let line = line_through((0.0, 1.0), (2.0, 5.0));
    assert_eq!(line.gradient, 2.0);
    assert_eq!(line.y_intercept, 1.0);
    println!("y = {}x + {}", line.gradient, line.y_intercept);
}
```

Each slot gets its meaning once, at the boundary; the arithmetic below then
reads in domain terms. The names also document the *caller's* convention (x
first, y second) at the point where that convention is consumed.

## Non-idiomatic

```rust,run
struct Line {
    gradient: f64,
    y_intercept: f64,
}

fn line_through(point1: (f64, f64), point2: (f64, f64)) -> Line {
    let gradient = (point2.1 - point1.1) / (point2.0 - point1.0);
    let y_intercept = point1.1 - gradient * point1.0;
    Line {
        gradient,
        y_intercept,
    }
}

fn main() {
    let line = line_through((0.0, 1.0), (2.0, 5.0));
    assert_eq!(line.gradient, 2.0);
    assert_eq!(line.y_intercept, 1.0);
    println!("y = {}x + {}", line.gradient, line.y_intercept);
}
```

Worse: the source's own avoid-this, a legal puzzle. `point2.1` is the only place
"the y-coordinate lives in slot 1" is recorded, and the reader must re-derive it
at every use; swap `.0` and `.1` across the gradient line and the function
builds a wrong-but-plausible line — `0.5x + 1` where the points say `2x + 1` —
with no compiler complaint, because both slots are `f64`. Destructuring pays the
naming cost once and makes each use self-describing, "in the same way that
field-access on a struct would".

## Related

- [dereference-explicitly-in-patterns](dereference-explicitly-in-patterns.md) — the same chapter's sibling pattern
  rule; destructure the tuple, then deref its slots visibly
- [use-newtype-to-distinguish-same-shaped-values](use-newtype-to-distinguish-same-shaped-values.md) — the structural fix when
  the tuple grows names worth carrying: `(f64, f64)` becomes `Point` with
  fields; also where the single-field `v.0` exception comes from
- [tuple-match-decision-tables](tuple-match-decision-tables.md) — the pattern form when the combination of
  values, not the values' names, is the decision

## Sources

Upstream: <https://github.com/canonical/rust-best-practices>

- rust-best-practices — src/pattern-matching-discipline.md ("Avoid numeric
  tuple-indexing"): the `line_through` pair — destructured `(x1, y1)`/`(x2, y2)`
  vs `point2.1 - point1.1` chains; numeric indexing "deprives us of the
  opportunity to insert a good name"; explicit exception for single-element
  newtype tuple structs
