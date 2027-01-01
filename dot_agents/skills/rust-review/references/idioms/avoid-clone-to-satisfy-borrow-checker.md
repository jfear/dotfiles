<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/avoid-clone-to-satisfy-borrow-checker.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Do not clone to make a borrow-checker error disappear; restructure the borrow

> TL;DR: when the borrow checker complains, fix the borrow — sequence, scope,
> split — because a `.clone()` added to silence the error creates a second copy
> that never synchronizes with the original.

## Use when / avoid when

Avoid when:

- A borrow-checker error (E0499/E0502) appears and the tempting patch is
  `.clone()`ing the variable so the borrow never touches the original — no
  second logical owner actually wants that copy.
- The clone is mutated afterwards while the original keeps being used (or the
  reverse): the two values silently diverge and later code reads stale data.
- The value is large (`Vec`, `HashMap`, `String`) and the clone was made to
  silence the compiler, not chosen on cost grounds.

Use instead:

- Sequence the uses: read before the mutable borrow starts or after its last use
  (non-lexical lifetimes — the compiler ends a borrow at its last use, not at
  the end of the scope), and wrap the mutating section in a nested scope when
  the region is not obvious.
- Borrow the field, index, or sub-struct the operation actually needs, instead
  of the whole value; [split-large-structs-for-independent-borrows](split-large-structs-for-independent-borrows.md) (by
  structure) and [phase-split-read-write-borrows](phase-split-read-write-borrows.md) (by time) cover the two
  shapes.
- Several owners genuinely wanting shared data: `Rc`/`Arc` clone the handle and
  share one copy of the data — that is the deliberate tool, not `Clone` on the
  payload.
- Prototypes and learning-ownership code: an admitted "slow but compiles" clone
  is acceptable when you prefer readability over performance; run `cargo clippy`
  to catch the accidental ones.

## Idiomatic

```rust
#[derive(Debug)]
struct Config {
    paths: Vec<String>,
}

fn add_default(cfg: &mut Config) {
    cfg.paths.push(String::from("/usr/local"));
}

fn main() {
    let mut cfg = Config {
        paths: vec![String::from("/etc")],
    };
    println!("planning with: {cfg:?}");
    add_default(&mut cfg);
    assert_eq!(cfg.paths.len(), 2);
    println!("after add_default: {cfg:?}");
}
```

The read happens before the mutable borrow, so the two never overlap and there
is nothing to silence. One owner, one source of truth, no allocation.

## Non-idiomatic

```rust
#[derive(Clone, Debug)]
struct Config {
    paths: Vec<String>,
}

fn add_default(cfg: &mut Config) {
    cfg.paths.push(String::from("/usr/local"));
}

fn main() {
    let mut cfg = Config {
        paths: vec![String::from("/etc")],
    };
    // Original conflict: printing `cfg` while `&mut cfg` is live is E0499.
    // The clone "fix" makes the borrow never touch the original.
    let staged = &mut cfg.clone();
    println!("planning with: {cfg:?}");
    add_default(staged);
    assert_eq!(cfg.paths.len(), 1);
    println!("cfg never changed: {cfg:?}");
}
```

Worse: the clone turns the borrow into an independent second variable —
`add_default` mutates the copy while `cfg` silently keeps its old contents (the
assert proves it), so the error is gone but the code is wrong. Even when
divergence is harmless, you paid an allocation and a full copy for nothing. The
patterns book puts it plainly: "any changes between the two are not synchronized
— as if two completely separate variables exist," and clones "should be
deliberate, with full understanding of the consequences."

## Related

- [use-mem-take-to-move-out-of-borrow](use-mem-take-to-move-out-of-borrow.md) — when the clone existed to move a
  value out through a `&mut`, `mem::take` replaces it without the copy
- [phase-split-read-write-borrows](phase-split-read-write-borrows.md) — when the conflict is the read/write
  overlap inside one method
- [split-large-structs-for-independent-borrows](split-large-structs-for-independent-borrows.md) — when the conflict is a
  helper borrowing the whole struct

## Sources

Upstream: <https://github.com/rust-unofficial/patterns> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- patterns — src/anti_patterns/borrow_clone.md: the `let y = &mut (x.clone());`
  example, the divergence warning, the note that `Rc`/`Arc` "handle `.clone()`
  intelligently" by sharing one copy, and the "sometimes it is fine to write
  inefficient code" carve-out (prototypes, learning, readability-first)
- Design-Patterns-and-Best-Practices-in-Rust —
  ch3/bad-calculator/src/cloning_everything.rs: `BadCalculator` derives `Clone`
  everywhere and clones variables and the whole token vector to dodge borrows;
  `BetterCalculator` reworks it with `BetterToken<'a>` holding
  `&'a BetterVariable` borrowed from the map — same behavior, no clones
