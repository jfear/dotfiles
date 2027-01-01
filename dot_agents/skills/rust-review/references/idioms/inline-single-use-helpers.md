<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/inline-single-use-helpers.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Inline single-use helper functions as blocks

> TL;DR: a helper with exactly one caller is a delimiter, not an abstraction —
> replace it and its parameter list with a block expression in the call site's
> scope whose tail expression is the value.

## Use when / avoid when

Use when:

- You just extracted a few lines into a function that has one call site and
  whose parameters are all values already in scope there — the signature is
  plumbing a block never needs.
- A multi-step value computation feeds a single binding mid-function: the
  source's GOOD shape,
  `let buf = { let mut buf = ...; buf.add_item(item); buf };`.
- Reviewing a diff that adds a helper "for clarity": a block plus a one-line
  comment delimits the step equally well, and "a block serves just as well ...
  but has access to all the context".

Avoid when:

- There is a second real caller — then extraction is reuse, the thing
  [split-function-called-with-literal-bool](split-function-called-with-literal-bool.md) explicitly asks for; this rule is
  only about helpers that stay single-use.
- The step needs its own early exit via `return` or `?`: inside a block those
  leave the *enclosing* function, so the step has to stay a helper — the guide's
  stated exception.
- The step must be named to exist — it recurses (a block cannot call itself;
  nest an `fn` at the end of the enclosing function instead), or the seam is one
  you want documented, unit-tested, or benchmarked, which is common when the
  code ships as a library.

## Idiomatic

```rust
use std::collections::HashMap;

fn main() {
    let words = ["beta", "alpha", "beta"];
    let prefix = 'b';

    // One step, one use: the block delimits it without inventing a
    // signature. `words` and `prefix` are already in scope, so widening the
    // step later touches this block alone.
    let counts: HashMap<&str, usize> = {
        let mut counts: HashMap<&str, usize> = HashMap::new();
        for word in words {
            if word.starts_with(prefix) {
                *counts.entry(word).or_default() += 1;
            }
        }
        counts
    };
    assert_eq!(counts.get("beta"), Some(&2));
    assert_eq!(counts.get("alpha"), None);
}
```

## Non-idiomatic

```rust
use std::collections::HashMap;

fn main() {
    let words = ["beta", "alpha", "beta"];
    let prefix = 'b';
    let counts = count_prefixed(&words, prefix);
    assert_eq!(counts.get("beta"), Some(&2));
    assert_eq!(counts.get("alpha"), None);
}

// One caller, so the signature is pure plumbing: every in-scope value the
// step grows to need (a suffix, a limit, a map reuse) must be threaded
// through it -- definition, call site, and body edited together.
fn count_prefixed<'s>(words: &[&'s str], prefix: char) -> HashMap<&'s str, usize> {
    let mut counts: HashMap<&str, usize> = HashMap::new();
    for word in words {
        if word.starts_with(prefix) {
            *counts.entry(*word).or_default() += 1;
        }
    }
    counts
}
```

Worse, per the source's rationale verbatim: "single-use functions change
frequently, adding or removing parameters adds churn. A block serves just as
well to delineate a bit of logic, but has access to all the context." The helper
version turns every widening of the step into a three-place edit — signature,
call site, body — while the block reads its inputs from the enclosing scope for
free. The second hazard arrives later: "re-using originally single-purpose
function often leads to bad coupling" — when a second caller appears, the helper
accretes parameters and mode flags to serve both, and the now-shared body
couples two use cases that never agreed to share. Note the asymmetry within the
same style guide: single-use *variables* are encouraged, "like blocks ... a
cognitively cheap abstraction" — the cheap part is naming without severing
scope; a one-call `fn` pays for a name by cutting the scope, and that is the
part the rule rejects.

## Related

- [name-multiline-condition-halves](name-multiline-condition-halves.md) — the same guide's encouragement of
  single-use *variables*, "a cognitively cheap abstraction" like blocks; this
  note is that instinct at step size
- [context-parameters-first](context-parameters-first.md) — for the helper that stays (it has a second
  caller or recurses): order its threaded parameters context-first
- [split-function-called-with-literal-bool](split-function-called-with-literal-bool.md) — mirror-image pressure: split on
  a flag nobody varies, then extract a helper for the genuinely shared middle;
  extract on reuse, not on length
- [prefer-free-functions-over-doer-objects](prefer-free-functions-over-doer-objects.md) — that rule shapes the outward
  API; this one shapes the inside of a function

## Sources

Upstream: <https://github.com/rust-lang/rust-analyzer>

- rust-analyzer — docs/book/src/contributing/style.md, "Helper Functions":
  "avoid creating single-use helper functions"; GOOD
  `let buf = { let mut buf = get_empty_buf(&mut arena); buf.add_item(item); buf };`
  vs BAD a `prepare_buf(&mut arena, item)` call plus its definition; "exception:
  if you want to make use of `return` or `?`"; rationale — single-use functions
  change frequently and parameters add churn, "a block serves just as well to
  delineate a bit of logic, but has access to all the context", "re-using
  originally single-purpose function often leads to bad coupling"
- rust-analyzer — docs/book/src/contributing/style.md, "Helper Variables":
  single-use variables are "a cognitively cheap abstraction" with context
  access, with a GOOD named-condition example (`rustfmt_not_installed`) — the
  encouragement this note's asymmetry rests on
- rust-analyzer — docs/book/src/contributing/style.md, "Local Helper Functions":
  nested helper `fn`s (the shape recursion forces) go at the end of the
  enclosing function, at most one level deep
