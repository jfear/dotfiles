<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/store-values-borrow-at-use-site.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Store values; take `&` at the use site, not in the `let`

> TL;DR: bind the owned value and write `&foo` where each call borrows it — a
> `let foo = &...` hides ownership in one character at the declaration and
> forces clones at every consumer that needs to own.

## Use when / avoid when

Use when:

- A call returns an owned value you will both read and later move: bind it
  owned, borrow `&value` per read, and the move stays available to whoever needs
  it.
- The type is `&T` where `T` is `!Copy`: the source's worry is that one
  character in the declaration, possibly many lines away, is the only signal the
  value was not moved — keep that signal at the use site instead.

Avoid when:

- Indexing or slicing: the source's own rule of thumb allows `&` in a `let` only
  there (`let first = &items[0];`), because no owned value exists to bind first.
- The reference is deliberately the interface — a reborrow handed to a nested
  call while the original stays in use — not a convenience binding.

## Idiomatic

```rust,run
struct Record {
    name: String,
}

fn build_name() -> String {
    "ada".to_string()
}

fn describe(name: &str) -> String {
    format!("{name}: engineer")
}

fn shout(text: &str) -> String {
    text.to_uppercase()
}

fn main() {
    // Bind the owned value once, then borrow at each use site.
    let name = build_name();
    let intro = describe(&name);
    let banner = shout(&name);
    // Ownership never went hidden, so a consumer that needs to own gets it.
    let record = Record { name };

    assert_eq!(intro, "ada: engineer");
    assert_eq!(banner, "ADA");
    assert_eq!(record.name, "ada");
    println!("{banner} — {intro}");
}
```

## Non-idiomatic

```rust
struct Record {
    name: String,
}

fn build_name() -> String {
    "ada".to_string()
}

fn describe(name: &str) -> String {
    format!("{name}: engineer")
}

fn shout(text: &str) -> String {
    text.to_uppercase()
}

fn main() {
    // The `&` sits on the declaration: the binding is a &String that owns
    // nothing, pointing at an unnamed temporary value.
    let name = &build_name();
    let intro = describe(name);
    let banner = shout(name);
    // A consumer that needs to own must now clone.
    let record = Record { name: name.clone() };

    assert_eq!(intro, "ada: engineer");
    assert_eq!(banner, "ADA");
    assert_eq!(record.name, "ada");
    println!("{banner} — {intro}");
}
```

Worse: `name` is a `&String` resting on a temporary whose owner is anonymous —
the compiler's temporary-storage magic (temporary lifetime extension) makes this
legal, and that is the problem: transfer of ownership stops being explicit, and
the single `&` at the declaration is the only trace that no value was held. The
consequence shows up the moment something needs to own — here `Record` pays a
`.clone()` the owned binding avoided. Store the value explicitly, take a
reference where needed; by the source's rule of thumb, `&` at the start of a
`let` value is justified only for indexing or slicing.

## Related

- [avoid-clone-to-satisfy-borrow-checker](avoid-clone-to-satisfy-borrow-checker.md) — the `.clone()` above is the tax a
  too-early `&` levies, the same clone-driven reasoning
- [use-mem-take-to-move-out-of-borrow](use-mem-take-to-move-out-of-borrow.md) — the mirror move: when a value is
  already trapped behind a borrow, `mem::take`/`mem::replace` gets it out
- [move-closures-when-capturing-ownership](move-closures-when-capturing-ownership.md) — a `move` closure captures what
  the binding owns; bind `&` in the `let` and there is nothing to move in

## Sources

Upstream: <https://github.com/canonical/rust-best-practices>

- rust-best-practices — site/src/code-discipline.md, "Reference scope": the
  compiler creates temporary storage for `let x = &expr`, but passing those
  around makes it "slightly harder to follow which type is being used",
  especially `&T` with `T: !Copy`, where one character in the declaration far
  from use is the only sign of no move; "store the value explicitly and take a
  reference where needed" so transfer of ownership is explicit; rule of thumb —
  use `&` at the start of a `let` value only when indexing or slicing; the
  `let foo = &from_func(); other_func(foo);` anti-snippet
