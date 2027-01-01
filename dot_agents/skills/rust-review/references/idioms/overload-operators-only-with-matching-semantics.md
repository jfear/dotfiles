<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/overload-operators-only-with-matching-semantics.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Implement `std::ops` traits only when your semantics truly match the operator

> TL;DR: every `std::ops` impl borrows its symbol's contract — `BitAnd` promises
> something intersection-like, `Mul` something multiplication-like; if your
> operation breaks that algebra, it is a method, not an operator.

## Use when / avoid when

Use when:

- The operation genuinely resembles the operator on its canonical types: `&` on
  permission or bit-flag sets is bit intersection — the same algebra integers
  have, so every reader's expectations transfer for free.
- The expected properties actually hold: api-guidelines' C-OVERLOAD names
  associativity for `Mul`; `&` additionally owes commutativity
  (`a & b == b & a`) and idempotence (`a & a == a`). Test them, do not assume
  them.
- You build a bit-flag newtype (a one-field wrapper over an integer bitmask):
  `BitAnd`/`BitOr` are exactly at home there — `&` is the one your reader will
  never mispredict.

Avoid when:

- You mainly want a short name for "combine", "merge", "append", "register":
  those are methods. A method promises nothing; the symbol promises the
  operator's whole algebra, and misusing it makes every call site a lie that
  compiles.
- An algebraic property fails: if `a & b != b & a` or `a & a != a`, whatever you
  wrote, it is not an AND — generic code, macros, and humans all reason with the
  algebra.
- The operator "works" but needs a paragraph of documentation to explain what
  `&` means here: that paragraph belongs in a method name.

## Idiomatic

```rust
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Permissions(u32);

impl Permissions {
    pub const READ: u32 = 1;
    pub const WRITE: u32 = 2;
    pub const EXEC: u32 = 4;

    pub fn bits(self) -> u32 {
        self.0
    }
}

// `&` on permissions is exactly intersection of the granted bits.
impl std::ops::BitAnd for Permissions {
    type Output = Permissions;

    fn bitand(self, rhs: Self) -> Self::Output {
        Permissions(self.0 & rhs.0)
    }
}

fn main() {
    let rw = Permissions(Permissions::READ | Permissions::WRITE);
    let rx = Permissions(Permissions::READ | Permissions::EXEC);
    let granted = rw & rx;
    // Intersection-like: only the shared bit survives.
    assert_eq!(granted.bits(), Permissions::READ);
    // The algebra the symbol promises actually holds.
    assert_eq!(rw & rx, rx & rw);
    assert_eq!(rw & rw, rw);
}
```

## Non-idiomatic

```rust
#[derive(Debug, Clone, PartialEq)]
pub struct Playlist {
    songs: Vec<String>,
}

impl Playlist {
    pub fn new(songs: &[&str]) -> Self {
        Self { songs: songs.iter().map(|s| s.to_string()).collect() }
    }

    pub fn songs(&self) -> &[String] {
        &self.songs
    }
}

impl std::ops::BitAnd for Playlist {
    type Output = Playlist;

    // Reads as "the songs on both playlists". Produces "all the songs,
    // in order".
    fn bitand(self, mut rhs: Self) -> Self::Output {
        let mut songs = self.songs;
        songs.append(&mut rhs.songs);
        Playlist { songs }
    }
}

fn main() {
    let morning = Playlist::new(&["alpha", "beta"]);
    let evening = Playlist::new(&["beta", "gamma"]);
    let shared = morning & evening;
    // Every reader expects one shared song; they get all four.
    assert_eq!(shared.songs().len(), 4);
    // The `&` algebra fails where a true intersection could not.
    let a = Playlist::new(&["alpha"]);
    let b = Playlist::new(&["beta"]);
    assert_ne!(a.clone() & b.clone(), b.clone() & a.clone());
    assert_ne!(a.clone() & a.clone(), a);
}
```

Worse, and invisible: nothing rejects this. The impl is legal, compiles clean,
passes its own tests — and the line `let shared = morning & evening;` tells
every reader a lie their eyes agree with, because the symbol does the asserting,
not your doc comment. Reviewers skim it, autocomplete offers it, and any code
that reasons with `&` — dedup logic, set algebra, a generic bound's assumed
properties — silently misbehaves: the asserts above show commutativity and
idempotence both broken, properties the intersection notation promises
unconditionally. Concatenation is `Add` at worst (that at least resembles a
symbol doing what it says) and `append`/`followed_by` at best: a method borrows
no contract, so it can betray none.

## Related

- [reserve-deref-for-smart-pointers](reserve-deref-for-smart-pointers.md) — C-DEREF is the sibling rule: the
  compiler-magic traits (here `std::ops`, there `Deref`) carry contracts the
  compiler itself will act on
- [implement-deref-to-expose-borrowed-view](implement-deref-to-expose-borrowed-view.md) — the disciplined narrow use of a
  contract-bearing trait, drawn on the same line
- [model-flag-sets-with-bitflags](model-flag-sets-with-bitflags.md) — where `BitAnd`/`BitOr` *are* at home: a
  bit-flag newtype is the semantics-matching case this rule rewards

## Sources

Upstream: <https://github.com/rust-lang/api-guidelines>

- api-guidelines — src/predictability.md (C-OVERLOAD): operators with built-in
  syntax come with strong expectations — "implement `Mul` only for an operation
  that bears some resemblance to multiplication (and shares the expected
  properties, e.g. associativity), and so on for the other traits"
