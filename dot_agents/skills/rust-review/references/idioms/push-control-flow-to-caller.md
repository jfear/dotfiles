<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/push-control-flow-to-caller.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Do not hide control flow inside functions; push it to the caller

> TL;DR: write `if cond { f() }` at the call site, not `if !cond { return; }`
> inside `f` — a callee that can silently no-op hides from its callers whether
> any of the work its signature promises actually happened.

## Use when / avoid when

Use when:

- A function opens by deciding whether to run at all — a feature flag, an
  environment check, `if !dirty { return; }` — so whether anything happens is
  data the caller never sees.
- Reading the signature cannot answer "did calling this do something?"; the body
  must be opened to find out.
- The condition is already computed at the call site for other reasons:
  rust-analyzer's rationale for the parent rule is that "call-site has more
  context" — put the branch where the context is.

Avoid when:

- The guard protects the callee's own invariant (an empty slice the body cannot
  handle, a zero divisor) rather than a policy of whether to run: validation
  belongs with the invariant, and [early-returns](early-returns.md) is the sanctioned in-callee
  shape.
- You are designing a published API: external callers must not be trusted to
  gate the call, so the function checks its preconditions and *reports*
  violations — an error, not a silent skip.
- There is no caller to push to — a callback, a trait method a framework
  invokes, a message handler: the branch has to stay inside, so make the skipped
  path observable (a return value, a log line) instead.

## Idiomatic

```rust
fn write_report(rows: &[u32], audit: &mut Vec<String>) {
    // No hidden skip: if this runs, it writes.
    let total: u32 = rows.iter().sum();
    audit.push(format!("report written: total={total}"));
}

fn main() {
    let mut audit: Vec<String> = Vec::new();

    // Whether the work happens is the caller's visible branch; the skipped
    // case is a decision on the record, not a silent no-op.
    let rows: Vec<u32> = Vec::new();
    if !rows.is_empty() {
        write_report(&rows, &mut audit);
    }
    assert!(audit.is_empty());

    let rows = vec![3u32, 4];
    if !rows.is_empty() {
        write_report(&rows, &mut audit);
    }
    assert_eq!(audit, ["report written: total=7"]);
}
```

## Non-idiomatic

```rust
fn write_report(rows: &[u32], audit: &mut Vec<String>) {
    if rows.is_empty() {
        // Hidden control flow: the call below may do nothing, and the
        // call site has no way to know.
        return;
    }
    let total: u32 = rows.iter().sum();
    audit.push(format!("report written: total={total}"));
}

fn main() {
    let mut audit: Vec<String> = Vec::new();
    write_report(&[], &mut audit);
    // Written-and-wrote-nothing, or never run at all? The call site cannot
    // tell, because the decision lives inside the callee.
    assert!(audit.is_empty());
}
```

Worse: the call `write_report(&[], &mut audit)` looks identical whether or not
it did its job, and the answer depends on a branch the caller cannot inspect or
override. rust-analyzer states the rule in one line — "do not hide control flow
inside functions, push it to the caller" — with GOOD `if cond { f() }` against
BAD `fn f() { if !cond { return; } ... }`, and flags it as "a special case of
the previous rule" (function preconditions in types; see
[express-preconditions-in-signature](express-preconditions-in-signature.md)). Two concrete costs follow. The skipped
case loses its meaning: in the idiomatic version the skipped branch is visible
at the call site and an `else` can log, count, or choose a different action;
inside the callee it is just nothing. And the policy is welded to the
implementation: a second caller that wants an empty report ("total=0") cannot
get one without editing the function. The style guide links matklad's
<https://matklad.github.io/2023/11/15/push-ifs-up-and-fors-down.html> as the
extended argument ("push ifs up"). Like its parent rule, the convention presumes
in-tree callers (callers in the same codebase) who can be asked to branch; a
published API cannot rely on that and must keep the check at the boundary —
reporting, never silently skipping.

## Related

- [express-preconditions-in-signature](express-preconditions-in-signature.md) — the general rule this one is "a
  special case of": prove-absence becomes a type, decide-whether becomes a
  branch, both at the call site
- [early-returns](early-returns.md) — the complementary half inside the callee: once the call is
  happening, guard clauses bail out early; this note decides whether it is
  called at all
- [split-function-called-with-literal-bool](split-function-called-with-literal-bool.md) — when the hidden branch is a flag
  no caller ever varies, split the function instead of moving the `if`
- [treat-option-as-zero-or-one-iterator](treat-option-as-zero-or-one-iterator.md) — the same dislike of disguised
  branching one level down: `for x in opt` is an `if let` in disguise

## Sources

Upstream: <https://github.com/rust-lang/rust-analyzer>

- rust-analyzer — docs/book/src/contributing/style.md, "Control Flow": "as a
  special case of the previous rule, do not hide control flow inside functions,
  push it to the caller"; GOOD `if cond { f() }` vs BAD
  `fn f() { if !cond { return; } ... }`; links
  <https://matklad.github.io/2023/11/15/push-ifs-up-and-fors-down.html>
