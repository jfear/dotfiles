<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/avoid-explicit-drop.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# End borrows with scoped blocks instead of calling `drop()`

> TL;DR: when a borrow must end early, wrap its user in `{ … }` — the braces
> make the lifetime a visible structure; a `drop()` call is a fact a reader (and
> a refactor) can miss.

## Use when / avoid when

Avoid when:

- You write `drop(x);` mid-body to end a borrow so the value behind it can be
  touched again: the call is easy to miss among busy lines, and correctness
  hinges on that one line staying exactly where it is.
- You reach for `.map(drop)` or `drop` as a discard callback in call chains —
  the same guideline wants `|_| ()` for ignored values, `.ok()` when
  deliberately dropping a `Result`'s error, and `?` with an explicit `Ok(())`
  when converting `Result<T>` to `Result<()>`.

Use instead:

- A `{ }` block around the code that needs the borrow: the braces highlight the
  lifetime in use; code that still needs the guard cannot move past the closing
  brace without a compile error, and the boundary itself cannot be deleted as
  one busy line.
- Natural scope exit at all: if the borrow is short, the smallest enclosing
  block — an `if` arm, a `for` body — may already be the right shape.
- An RAII guard whose cleanup runs at the same scope exit
  ([release-resources-in-drop](release-resources-in-drop.md)).

## Idiomatic

```rust,run
use std::cell::RefCell;

fn main() {
    let cell = RefCell::new(String::from("alpha"));
    {
        let mut borrowed = cell.borrow_mut();
        borrowed.push_str(" beta");
    } // the mutable borrow ends here, at a visible brace
    let appended = cell.borrow();
    assert_eq!(appended.as_str(), "alpha beta");
    println!("borrow ended at the closing brace");
}
```

The braces are the contract: everything that needs the `RefMut` — `RefCell`'s
borrow guard, checked at runtime (a conflicting borrow panics instead of failing
to compile) — lives inside, and the end of the borrow is structural — you can
see it, and code that still uses `borrowed` cannot drift out of the block
without a compile error. The guideline's own example is a file handle: write in
a `{ }` scope, then transmit after the handle is closed, instead of
`drop(file);` between the two.

## Non-idiomatic

```rust
use std::cell::RefCell;

fn main() {
    let cell = RefCell::new(String::from("alpha"));
    let mut borrowed = cell.borrow_mut();
    borrowed.push_str(" beta");
    drop(borrowed); // ends the borrow, but reads like one more busy line
    let appended = cell.borrow();
    assert_eq!(appended.as_str(), "alpha beta");
    println!("same result; the lifetime is a call, not a structure");
}
```

Worse: this compiles and runs correctly, and that is the trap. The `drop()` line
is the only thing ending the borrow — delete it during a cleanup, or slide
`let appended = cell.borrow();` above it, and the code still compiles while the
program now panics at runtime (`RefCell already mutably borrowed`), because the
`RefMut` outlives the second `borrow()` call. With the scoped-block shape the
boundary is a brace — sliding the second `borrow()` into the block still panics
at runtime, but a cleanup edit cannot silently delete the boundary the way it
deletes one busy line. The source's stated rationale is exactly this visibility:
braces "highlight the lifetimes of the values in use" while an explicit `drop`
is easily "nestled among many busy-looking lines of code".

## Related

- [release-resources-in-drop](release-resources-in-drop.md) — the fix shares its mechanism: both let scope
  exit run the cleanup, one by braces, one by the guard's destructor
- [destructors-never-fail-or-block](destructors-never-fail-or-block.md) — what the `Drop` runs at those scope
  exits may never panic or block

## Sources

Upstream: <https://github.com/canonical/rust-best-practices>

- rust-best-practices — site/src/code-discipline.md ("Avoid explicit `drop`
  calls"): "If a value must be dropped early, create a new scope with curly
  braces rather than using an explicit `drop` call"; the `log` example braces
  the file-write versus `drop(file);` plus `.map(drop)`; `drop` must not discard
  values in call chains (`|_| ()`, `.ok()`, `?` with `Ok(())`)
