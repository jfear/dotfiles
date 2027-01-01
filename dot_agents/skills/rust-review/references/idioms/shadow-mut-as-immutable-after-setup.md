<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/shadow-mut-as-immutable-after-setup.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Shadow a `mut` binding as immutable once its preparation is done

> TL;DR: when a value is mutated only during setup and only read afterwards,
> rebind it (`let data = data;`) so the compiler rejects any later mutation.

## Use when / avoid when

Use when:

- You prepare a value — sort, dedup, parse, truncate — and every consumer below
  only inspects it; the rebind makes "read-only from here on" a compiler-checked
  fact rather than a comment.
- The setup is one straight line of mutation on one value, so a single trailing
  `let data = data;` is enough to seal it.

Avoid when:

- The value genuinely keeps changing through the rest of the scope — rebinding
  then just hides the real lifecycle behind an immutable-looking name.
- The new binding changes type or meaning — that is conversion shadowing, which
  follows its own budget ([shadowing-discipline](shadowing-discipline.md)); this rule is the same-type,
  same-value case whose only change is `mut` disappearing.

## Idiomatic

```rust
fn load_scores() -> Vec<i32> {
    vec![5, 3, 9, 1]
}

fn main() {
    let mut data = load_scores();
    data.sort();
    let data = data;

    assert_eq!(data, vec![1, 3, 5, 9]);
    println!("scores ready and sealed: {data:?}");
}
```

After `let data = data;` the binding is not `mut`, so `data.push(..)` anywhere
below is a compile error. The book phrases the payoff exactly there: "compiler
ensures that you don't accidentally mutate data after some point." The
redefinition keeps the name — consumers read `data`, not `data_sorted_readonly`.

## Non-idiomatic

```rust
fn load_scores() -> Vec<i32> {
    vec![5, 3, 9, 1]
}

fn report() -> usize {
    let mut data = load_scores();
    data.sort();
    data.push(0);
    data.iter().filter(|&&score| score > 4).count()
}

fn main() {
    let count = report();
    assert_eq!(count, 2);
    println!("{count} scores above 4 after a mutation nothing was supposed to allow");
}
```

Worse: `data` stays `mut` for the whole function, so the line `data.push(0)`
compiles even though every consumer was written against the sorted invariant.
The reader — or a future editor — must scan the entire remaining scope to find
out whether the value can still change; the sealed version answers that in one
look. The book lists the honest cost of the idiom: one extra line, and in the
nested-block variant ([scope-mut-to-construction](scope-mut-to-construction.md)), extra indentation.

## Related

- [scope-mut-to-construction](scope-mut-to-construction.md) — the nested-block twin: `mut` never escapes the
  construction block instead of being sealed after it
- [shadowing-discipline](shadowing-discipline.md) — the budget for shadowing in general; this rebind is
  its sanctioned same-type case
- [rebind-to-control-closure-capture](rebind-to-control-closure-capture.md) — the same rebinding trick aimed at
  closure capture policy rather than mutability

## Sources

Upstream: <https://github.com/rust-unofficial/patterns>

- patterns — src/idioms/temporary-mutability.md ("Temporary mutability"): data
  prepared then only inspected; redefine the mutable variable as immutable, by
  rebinding (`let data = data;`) or by nested block; advantage: the compiler
  ensures you don't accidentally mutate after some point; disadvantage: extra
  indentation or an extra return/redefine line
