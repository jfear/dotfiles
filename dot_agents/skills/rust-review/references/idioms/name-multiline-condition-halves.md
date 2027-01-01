<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/name-multiline-condition-halves.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Bind multi-line condition halves to named boolean variables

> TL;DR: when a guard or `if` condition would wrap onto a second line, lift it
> into a `let name = cond_a || cond_b;` above the branch — the name documents
> intent, keeps the match arms well-formed, and can be printed while debugging.

## Use when / avoid when

Use when:

- The condition no longer fits one line — this is the exact point where
  rust-analyzer's GOOD/BAD pair separates a named boolean from a guard split
  across three lines.
- The reader can check the operators but not the *reason*: two `contains` calls
  are mechanics, `rustfmt_not_installed` is the intent, and the name lives at
  the decision itself instead of in a comment.
- A guard fails inside a test you didn't write: bound to a variable the
  intermediate boolean is printable ("extra variables help during debugging,
  they make it easy to print/view important intermediate results").

Avoid when:

- The condition fits one line — a name the reader must look up costs more than
  the disjunction it saves; the trigger is width and opacity, not the mere
  presence of `||` or `&&`.
- The predicate is stable and more than one site wants it — a reusable predicate
  earns a function, not a per-site binding; the same style guide discourages
  single-use *functions* while encouraging single-use *variables*.

## Idiomatic

```rust
fn main() {
    let exit_code: Option<i32> = Some(1);
    let stderr = "error: rustfmt not available: no such command";

    // The disjunction gets a name; the guard then reads as intent.
    let rustfmt_not_installed =
        stderr.contains("not installed") || stderr.contains("not available");

    let verdict = match exit_code {
        Some(0) => Ok("formatted"),
        Some(1) if rustfmt_not_installed => Err("check could not run"),
        Some(1) => Err("style violations"),
        _ => Err("unexpected exit"),
    };
    assert_eq!(verdict, Err("check could not run"));
}
```

## Non-idiomatic

```rust
fn main() {
    let exit_code: Option<i32> = Some(1);
    let stderr = "error: rustfmt not available: no such command";

    let verdict = match exit_code {
        Some(0) => Ok("formatted"),
        Some(1)
            if stderr.contains("not installed")
                || stderr.contains("not available") =>
            Err("check could not run"),
        Some(1) => Err("style violations"),
        _ => Err("unexpected exit"),
    };
    assert_eq!(verdict, Err("check could not run"));
}
```

Worse, in exactly the shape the guide's BAD example anticipates: the guard
breaks across three lines and the `=>` arm drifts away from the pattern it
belongs to, so the match stops reading as a table. Nothing checks this for you —
clippy simplifies boolean algebra (`nonminimal_bool`) but no default lint ever
says "this guard is long, name it", and rustfmt formats the broken form as
happily as the named one. The cost lands on the reader and the debugger instead:
the reader re-derives the disjunction's meaning on every pass, and the debugger
cannot print the intermediate without editing the guard first. The guide's
rationale prices the fix as cheap — "like blocks, single-use variables are a
cognitively cheap abstraction, as they have access to all the context", and
naming the condition "often improves clarity and leads to nicely formatted
code". The original BAD uses a negated conjunction
(`!contains(..) && !contains(..)`), which adds a De Morgan step to every read on
top of the wrapping.

## Related

- [inline-single-use-helpers](inline-single-use-helpers.md) — the same guide's other half: single-use
  *functions* are churn to be inlined, single-use *variables* are the cheap
  abstraction; this note is the cheap half
- [de-nest-combinator-chains](de-nest-combinator-chains.md) — the same move at expression size: bind
  intermediates to names before asking the reader to hold one big expression
- [early-returns](early-returns.md) — both shape conditionals inside a body; a named guard is
  the early return's readable sibling

## Sources

Upstream: <https://github.com/rust-lang/rust-analyzer>

- rust-analyzer — docs/book/src/contributing/style.md, "Helper Variables":
  "introduce helper variables freely, especially for multiline conditions"; GOOD
  `let rustfmt_not_installed = captured_stderr.contains("not installed") || captured_stderr.contains("not available");`
  feeding the guard `Some(1) if !rustfmt_not_installed` vs BAD the same
  condition inlined and wrapped across the match arm; rationale — single-use
  variables are "a cognitively cheap abstraction" with access to all context,
  they "help during debugging", and naming a condition inside `if` "improves
  clarity and leads to nicely formatted code"
