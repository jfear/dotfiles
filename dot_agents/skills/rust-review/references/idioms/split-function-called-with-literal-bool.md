<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/split-function-called-with-literal-bool.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Split a function whose callers always pass literal `true`/`false`/`Some`/`None`

> TL;DR: if every call site passes a literal to a `bool` or `Option` parameter,
> the parameter models a caller-side choice nobody makes — split the function in
> two and extract the shared part into a helper.

## Use when / avoid when

Use when:

- You grep a `bool` or `Option` parameter and every argument at every call site
  is a literal — `foo(None)`, `foo(Some(bar))`, `bar(true)` — so the parameter
  never carries a computed value.
- The body shows the symptom rust-analyzer calls "false sharing": "additional
  `if` branching inside for two different cases" — two control flows living in
  one signature, each reader of each call site forced to trace which path their
  literal takes.
- The two branches are mostly disjoint work; whatever they genuinely share moves
  out into a common helper rather than staying joined by the flag.

Avoid when:

- Any caller computes the flag — config parsing, a match result, user input.
  Then the branch is real work in one place; keep the single function and fix
  the *name* instead ([replace-bool-params-with-named-types](replace-bool-params-with-named-types.md)).
- The flag is one of several co-varying options threaded through layers —
  packing beats splitting there ([config-struct-over-many-params](config-struct-over-many-params.md)).
- The two halves after splitting would be near-identical one-liners; two names
  for a one-line difference is churn of a different kind — the "false sharing"
  rationale only holds when the paths actually differ.

## Idiomatic

```rust
struct Bar {
    label: String,
}

// The genuinely shared part — "extract *that* into a common helper".
fn footer() -> String {
    String::from("-- end")
}

fn plain_report() -> String {
    format!("report {}", footer())
}

fn bar_report(bar: Bar) -> String {
    format!("report {} {}", bar.label, footer())
}

fn caller_a() -> String {
    plain_report()
}

fn caller_b() -> String {
    bar_report(Bar {
        label: String::from("q3"),
    })
}

fn main() {
    assert_eq!(caller_a(), "report -- end");
    assert_eq!(caller_b(), "report q3 -- end");
}
```

## Non-idiomatic

```rust
struct Bar {
    label: String,
}

fn report(bar: Option<Bar>) -> String {
    // "false sharing": two control flows depending on a literal the
    // caller could have encoded by picking a different function.
    match bar {
        Some(bar) => format!("report {} -- end", bar.label),
        None => String::from("report -- end"),
    }
}

fn caller_a() -> String {
    report(None)
}

fn caller_b() -> String {
    report(Some(Bar {
        label: String::from("q3"),
    }))
}

fn main() {
    assert_eq!(caller_a(), "report -- end");
    assert_eq!(caller_b(), "report q3 -- end");
}
```

Worse, in rust-analyzer's words: such functions display "false sharing" — they
"have additional `if` branching inside for two different cases" even though no
caller ever supplies a non-literal. Splitting simplifies each path and removes
cross-dependencies between the two paths: `plain_report` no longer mentions
`Bar` at all, `bar_report` no longer carries an arm that exists only because the
other caller exists. The flag version also makes the impossible state
representable — nothing in the type says `None` is the only option `caller_a`
could pass, so readers audit reachability the compiler could audit for them. One
caution from the same rule: don't duplicate the shared work — "If there's common
code between `foo` and `foo_with_bar`, extract *that* into a common helper" (the
`footer` above).

This rule and its sister note [replace-bool-params-with-named-types](replace-bool-params-with-named-types.md) are
remedies keyed to different triggers, and the trigger is the value's origin: if
a `bool` parameter ever receives a *computed* value, api-guidelines' advice
applies — give the choice a named type so call sites speak. rust-analyzer's
split only earns its two names when the argument is dead-literal everywhere, and
rust-analyzer itself notes such parameters are usually dead weight: the
parameter is not conveying meaning, it is relaying a constant.

## Related

- [replace-bool-params-with-named-types](replace-bool-params-with-named-types.md) — the other remedy for the same
  parameter: retype it when callers *do* compute the value; split it when they
  never do
- [config-struct-over-many-params](config-struct-over-many-params.md) — when the never-varied flags are many and
  threaded through layers, pack them instead of splitting per flag
- [model-optional-arguments-with-builders-or-options](model-optional-arguments-with-builders-or-options.md) — `Option<T>` params are
  the recommended shape for genuinely optional arguments; this note is the
  carve-out for ones that were never optional in practice
- [early-returns](early-returns.md) — the same taste for removing always-true/always-false
  branches from a body
- [inline-single-use-helpers](inline-single-use-helpers.md) — mirror-image pressure: splitting is not
  license to multiply single-use wrappers

## Sources

Upstream: <https://github.com/rust-lang/rust-analyzer>

- rust-analyzer — docs/book/src/contributing/style.md, "Prefer Separate
  Functions Over Parameters": if a `bool`/`Option` parameter "is always called
  with `true`, `false`, `Some` and `None` literals, split the function in two" —
  GOOD `foo()` + `foo_with_bar(Bar::new())` vs BAD `foo(Option<Bar>)` called
  `foo(None)` / `foo(Some(Bar::new()))`; rationale — "false sharing", extra `if`
  branching, split simplifies each path and removes cross-dependencies; extract
  common code into a helper
