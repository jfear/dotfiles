<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/intern-shared-immutable-state-with-rc.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Intern bulk immutable state behind an `Rc` cache so instances share it

> TL;DR: when thousands of instances carry the same heavy immutable data, keep
> one copy in an internal `HashSet<Rc<T>>` cache and let instances hold `Rc`
> pointers — Flyweight as a private cache behind a stable API.

## Use when / avoid when

Use this shape when:

- Many instances exist and a bulk part of each is identical: tree kinds, glyph
  definitions, row metadata — the per-instance unique part (coordinates) is
  small, the shared part is strings and structures.
- The shared part is immutable and comparable: `Eq` + `Hash` let a `HashSet`
  deduplicate it, and nobody needs to mutate one "copy".
- The public API must stay stable while the memory layout changes — the cache is
  "an internal cache hidden behind a settle Facade-like API" (one simplified
  front door), invisible to callers.

Avoid when:

- The shared part is small (a tag, a number): an `Rc` costs a pointer, an
  allocation header, and reference-count traffic — inline it or use `Cow`
  ([use-cow-to-clone-only-on-write](use-cow-to-clone-only-on-write.md)).
- Instances must mutate the shared part independently: that is not Flyweight;
  keep mutable state out of the interned value (interior mutability, mutation
  through a shared reference, is its own trade —
  [prefer-mut-plumbing-over-rc-refcell](prefer-mut-plumbing-over-rc-refcell.md)).
- Sharing crosses threads: swap `Rc` for `Arc` — or pass the common part as `&T`
  if lifetimes allow.
- Keys are unbounded: the cache grows forever unless bounded (the README notes
  it can be a FIFO too — eviction is your call).

## Idiomatic

```rust,run
use std::collections::HashSet;
use std::rc::Rc;

/// The bulk immutable part shared by many cells. Eq + Hash so the HashSet can
/// deduplicate it.
#[derive(Clone, PartialEq, Eq, Hash)]
struct Glyph {
    sprite: String,
    palette: String,
}

#[derive(Clone)]
struct Cell {
    x: u32,
    y: u32,
    glyph: Rc<Glyph>,
}

#[derive(Default)]
struct Canvas {
    cache: HashSet<Rc<Glyph>>, // opaque internals: could be a FIFO or a Vec
    cells: Vec<Cell>,
}

impl Canvas {
    /// Stable public API: callers hand over full data and never learn that
    /// identical kinds are one allocation.
    fn draw_cell(&mut self, x: u32, y: u32, glyph: Glyph) {
        // Get-or-insert: the resident copy stays authoritative, so every cell
        // of the same kind points at the very same Rc.
        let shared = match self.cache.get(&glyph) {
            Some(seen) => seen.clone(),
            None => {
                let fresh = Rc::new(glyph);
                self.cache.insert(Rc::clone(&fresh));
                fresh
            }
        };
        self.cells.push(Cell { x, y, glyph: shared });
    }

    fn cache_len(&self) -> usize {
        self.cache.len()
    }
}

fn main() {
    let mut canvas = Canvas::default();
    for i in 0..100_000 {
        let glyph = if i % 2 == 0 {
            Glyph {
                sprite: String::from("oak"),
                palette: String::from("green"),
            }
        } else {
            Glyph {
                sprite: String::from("birch"),
                palette: String::from("amber"),
            }
        };
        canvas.draw_cell(i % 400, i / 400, glyph);
    }
    // 100_000 cells, but only two Glyph allocations ever stay alive
    assert_eq!(canvas.cache_len(), 2);
    assert!(Rc::ptr_eq(&canvas.cells[0].glyph, &canvas.cells[100].glyph));
    // 50_000 even-indexed cells share one Glyph, plus the cache's own handle
    assert_eq!(Rc::strong_count(&canvas.cells[0].glyph), 50_001);
    // the per-instance part (coordinates) stayed outside the shared value
    assert_eq!((canvas.cells[401].x, canvas.cells[401].y), (1, 1));
    println!(
        "{} cells, {} cached glyphs",
        canvas.cells.len(),
        canvas.cache_len()
    );
}
```

This is the Flyweight worked example — 100,000 trees of two kinds drawn for
"1688KB … instead of 4492KB". Three parts: the interned value derives
`Eq`/`PartialEq`/`Hash`; the cache is a `HashSet<Rc<TreeKind>>` so "it can hold
only a single instance" of a kind; each tree stores `Rc<TreeKind>`, where clone
"increases a reference counter instead of real cloning". The essential
refinement over a literal `insert(Rc::new(kind.clone()))` on every call is
get-or-insert: re-inserting a fresh `Rc` each time leaves earlier instances
pointing at earlier allocations, and the README's memory math (two `TreeKind`s
for 100,000 trees) only holds when the resident copy is reused, as above. The
cache must stay private — "we try to optimize internals without changing a
public method, otherwise we could always pass a common part from top to bottom".

## Non-idiomatic

```rust
#[derive(Clone, PartialEq, Eq, Debug)]
struct Glyph {
    sprite: String,
    palette: String,
}

struct Cell {
    x: u32,
    y: u32,
    glyph: Glyph, // full bulk copy per cell
}

#[derive(Default)]
struct Canvas {
    cells: Vec<Cell>,
}

impl Canvas {
    fn draw_cell(&mut self, x: u32, y: u32, glyph: &Glyph) {
        self.cells.push(Cell {
            x,
            y,
            glyph: glyph.clone(), // deep copy, every call
        });
    }
}

fn main() {
    // The caller must own and keep a master copy forever — that is the leak:
    // the shared part has no home except the top of the call chain.
    let master = Glyph {
        sprite: String::from("oak"),
        palette: String::from("green"),
    };
    let mut canvas = Canvas::default();
    for i in 0..1_000 {
        canvas.draw_cell(i % 40, i / 40, &master);
    }
    assert_eq!(canvas.cells[999].glyph, master);
    // One logical change now means rewriting every copy:
    for cell in &mut canvas.cells {
        cell.glyph.palette = String::from("amber");
    }
    assert!(canvas.cells.iter().all(|c| c.glyph.palette == "amber"));
    // and the "single source" has silently drifted from its instances.
    assert_ne!(master.palette, "amber");
    println!("1000 deep copies, one of them the master");
}
```

Worse: every instance deep-copies the whole bulk part — the README sizes it at
46 vs 16 bytes per tree — and the common part has nowhere to live except a
master value every caller must carry, which is exactly the "pass a common part
from top to bottom" burden the cache exists to remove. Because the copies have
no identity, a change to one logical kind becomes a rewrite of every instance
(the loop above), any copy can drift from the master unnoticed (the final
`assert_ne!` proves they have), and comparing kinds means comparing strings
instead of one `Rc::ptr_eq`.

## Related

- [use-cow-to-clone-only-on-write](use-cow-to-clone-only-on-write.md) — the same enemy (needless `clone`) from
  the single-value side: `Cow` defers one clone until a write, interning shares
  one copy across all readers
- [prefer-mut-plumbing-over-rc-refcell](prefer-mut-plumbing-over-rc-refcell.md) — `Rc` of immutable data is the
  uncontroversial half of shared ownership; the cost signal is `RefCell`, not
  the pointer
- [wrap-shared-mutability-at-boundary](wrap-shared-mutability-at-boundary.md) — if the interned part ever needs to
  change, the mutation belongs behind a lock at the boundary, not inside every
  instance
- [avoid-global-mutable-state](avoid-global-mutable-state.md) — the cache is owned by a struct (`Forest`,
  here `Canvas`), not a global; sharing is explicit

## Sources

Upstream: <https://github.com/RefactoringGuru/design-patterns-rust>

- design-patterns-rust — structural/flyweight/README.md: Flyweight as "an
  internal cache hidden behind a settle Facade-like API"; the RAM stats for
  100,000 trees (two `TreeKind`s, "1688KB … instead of 4492KB"); the stable
  `plant_tree` signature and why the cache is opaque; `Rc` "to get the reference
  on the tree kind without cloning a full structure"; `TreeKind` "must derive
  `Eq`, `PartialEq`, and `Hash`"
- design-patterns-rust — structural/flyweight/forest.rs:
  `Forest { cache: HashSet<Rc<TreeKind>>, trees: Vec<Tree> }`, `plant_tree`
  inserting into the cache and referencing the stored kind from each `Tree`;
  forest/tree.rs defines `TreeKind` and the `Tree { x, y, kind: Rc<TreeKind> }`
  per-instance layout
