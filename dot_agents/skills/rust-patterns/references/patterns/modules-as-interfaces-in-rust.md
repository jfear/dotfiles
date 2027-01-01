<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/modules-as-interfaces-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Modules as interfaces in Rust — visibility is the interface: private modules hide the structure, `pub use` re-exports a flat vocabulary, and the dependency arrows point one way, data flowing down

> TL;DR: Rust enforces at compile time what OO packages only promised: a crate's
> API is exactly its `pub` surface, so modules *are* the interfaces — organize
> internals freely, re-export what users need, and keep the call graph flowing
> downward through layers that never reach back up.

## The problem in unidiomatic Rust

In class-based languages the package says nothing to the compiler — any `public`
class inside is reachable by path, so "internal" structure leaks the moment
someone copies an import line, and callers grow dependencies on
`com.app.impl.internals.scheduler`. The fix people learn is convention:
review-enforced import rules, `@Internal` javadoc tags, ArchUnit tests bolted on
later.

The unidiomatic Rust equivalents miss the enforcement in both directions:

- marking every module `pub` "so the tests can reach them" — the crate surface
  becomes the directory tree, and every internal type is now semver-committed
  API;
- or the reverse obsession with structure: exposing nested paths
  (`mycrate::protocol::internal::broker::Broker`) so callers must learn the
  internal organization to use the library at all.

Both fail the same test: the *interface* — the set of names the outside world
may touch — is accidental rather than chosen. In Rust it doesn't have to be:
"every item is private by default", privacy applies to modules themselves, and
`pub use` lets a crate say *what* is exposed independently of *where* it
lives.[^1] [^3]

## The Rust rendering

Two orthogonal tools — private `mod` for where the code lives, `pub use` for
what callers see — one boundary:

```text
  lib.rs (the chosen interface)        src/ (the actual structure)
  ────────────────────────────         ─────────────────────────────
  pub use broker::Broker;       ◄────  mod broker;    (private)
  pub use message::{…};         ◄────  mod message;   (private)
  pub use error::{Error,Result};◄────  mod error;     (private)
                                       mod storage;   (private — not
                                         ▲               re-exported:
                                         │               unnameable outside)
              data flow:  producer ──────┤ broker
                              consumer ──┘
```

The book's chapter-9 service is exactly this facade: `lib.rs` is nearly all
re-export — `pub use broker::Broker;`, `pub use message::{Message, Event};` —
over `mod` declarations that stay private, including `mod storage;`, which is
never re-exported: outside the crate, the storage layer cannot even be
named.[^2] Callers import `samsa::Broker` from a flat vocabulary; the directory
tree is invisible to them. The book calls this *modules as interfaces* — the
module is where the interface is drawn, and re-exporting is how the drawn
interface gets a public address. The standard library itself is organized this
way, and the Rust Book quotes the same `pub use` technique as "making a name
available for any code to use from a new scope".[^1]

One file, the pattern complete — private structure, chosen surface:

```rust,warn
mod alignment {
    // Real module: `internals` stays private — re-exported API is the
    // only name outsiders can reach.
    pub struct Aligner {
        seed: usize,
    }

    mod internals {
        pub fn match_score(query: &[u8], target: &[u8]) -> i64 {
            query
                .iter()
                .zip(target)
                .filter(|(q, t)| q == t)
                .count() as i64
        }
    }

    impl Aligner {
        pub fn new(seed: usize) -> Self {
            Self { seed }
        }

        pub fn score(&self, query: &[u8], target: &[u8]) -> i64 {
            // seed stands in for a scoring-tuning parameter
            internals::match_score(query, target) + self.seed as i64
        }
    }
}

// lib.rs role: the chosen interface, decoupled from the structure.
pub use alignment::Aligner;

fn main() {
    let al = Aligner::new(1);
    assert_eq!(al.score(b"ACGT", b"ACGA"), 4);
    println!("callers know `Aligner`; `internals` is unnameable outside");
}
```

Reaching around the interface is a compile error, not a review comment:

```rust,ignore
mod alignment {
    pub struct Aligner;

    mod internals {
        pub fn match_score(_query: &[u8], _target: &[u8]) -> i64 {
            0
        }
    }
}

pub use alignment::Aligner;

fn main() {
    let _a = Aligner;
    // fails: module `internals` is private
    let s = alignment::internals::match_score(b"AC", b"AC");
    println!("{s}");
}
```

The second half of the claim — the book's "data flows downward" — is the same
visibility discipline applied to *direction*: bottom layers own the data and
expose only in-parameters and queries; they never hold references upward. The
chapter's cast is explicit about it: "Producers only push data downward — they
never receive data back"; the storage module is "the bottom of our data flow —
data only flows IN", its one upward path a query (`fetch`) that returns data
without mutating state.[^2] Visibility is what makes the arrows checkable: if
`storage` could name `Broker`, an upward call would eventually appear; with the
upper modules private to their users and types moving downward as owned values,
there is no back edge to draw.

Ecosystem lens: blessed.rs carries no entry for module layout (checked
2026-12-30) — the pattern is language-level, not crate-shaped.[^4] Its ecosystem
shadows: `prelude` modules that hand out the chosen vocabulary in one `use`
([expose-prelude-module](../../../rust-review/references/idioms/expose-prelude-module.md)), and the "prefer small crates" advice that makes the
*crate* boundary — versioning, docs, semver — the coarse-grained twin of this
one ([prefer-small-single-purpose-crates](../../../rust-review/references/idioms/prefer-small-single-purpose-crates.md)).

## When it earns its keep

- Every library crate, always: the `pub` surface is a semver contract, so
  choosing it deliberately (`mod` private, re-export the vocabulary) is the
  default the pattern prescribes.
- Internal structure differs from the user's mental model — re-export so
  "customers" see a domain-shaped API while the code keeps an engineering-shaped
  tree.[^1]
- Layered services (producer/broker/store, ingest/index/query): draw arrows down
  through private modules and pass owned types down; queries come back up as
  return values only.[^2]
- Multi-crate workspaces: the same rule one level up — `pub(crate)` inside,
  re-exported facade between crates
  ([keep-struct-fields-private-unless-data-only](../../../rust-review/references/idioms/keep-struct-fields-private-unless-data-only.md) for the field-level
  analogue).

## When the language ate it

- Import-lint configuration and architecture tests: mostly eaten — the compiler
  already rejects paths through private modules, and `cargo publish --dry-run`
  plus `cargo doc` show the true surface.
- `@Internal` annotation conventions: eaten — undocumented-but-`pub` is the
  smell to hunt instead; if it's `pub`, it's API, so make it not `pub` (or
  `pub(crate)`).
- Runtime plugin "interfaces": not this pattern's territory — module privacy is
  compile-time; open extension points need traits, and sealing decides who may
  implement ([sealed-trait-in-rust](sealed-trait-in-rust.md)).
- The GoF Interface type itself: [facade-in-rust](facade-in-rust.md) already records that modules
  and crates are Rust's facades — this note is the wiring diagram for that
  verdict.

## Related

- [facade-in-rust](facade-in-rust.md) — the GoF pattern whose "modules are the facade" verdict
  this note elaborates
- [mod-rs-declarations-only](../../../rust-review/references/idioms/mod-rs-declarations-only.md) — the sibling rule for what a `mod.rs` may
  contain once the interface is drawn
- [expose-prelude-module](../../../rust-review/references/idioms/expose-prelude-module.md) — packaging the chosen surface for easy import
- [prefer-small-single-purpose-crates](../../../rust-review/references/idioms/prefer-small-single-purpose-crates.md) — the same boundary one size up
- [keep-struct-fields-private-unless-data-only](../../../rust-review/references/idioms/keep-struct-fields-private-unless-data-only.md) — the field-level analogue
- [contained-mutability-in-rust](contained-mutability-in-rust.md) — hiding *mutation* behind the interface this
  note hides *structure* behind
- [newtype-in-rust](newtype-in-rust.md) — interface narrowing at the type level

## References

[^1]: Steve Klabnik & Carol Nichols. *The Rust Programming Language* — §7.4
    "Bringing Paths into Scope with the use Keyword", §"Re-exporting Names with
    `pub use`": "To enable code outside that scope to refer to that name as if
    it had been defined in that scope, we can combine `pub` and `use`…
    Re-exporting is useful when the internal structure of your code is different
    from how programmers calling your code would think about the domain… With
    `pub use`, we can write our code with one structure but expose a different
    structure":
    <https://doc.rust-lang.org/book/ch07-04-bringing-paths-into-scope-with-the-use-keyword.html>.

[^2]: Evan Williams. *Design Patterns and Best Practices in Rust* (Packt, 2026),
    ch9 "Architectural Patterns… " — modules-as-interfaces via a `lib.rs` of
    private `mod` declarations plus `pub use` re-exports (`storage` never
    re-exported), "data flows downward" layering with `Producer`s that "only
    push data downward — they never receive data back" and `Storage` as "the
    bottom of our data flow — data only flows IN" with queries as the sole
    upward path; paraphrased, reworked into original examples. Repo (MIT), ideas
    adapted with attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>.

[^3]: The Rust Reference — "Visibility and Privacy": "By default, everything is
    private" (with the two exceptions of trait items and enum variants in `pub`
    types); on re-exports: "any external crate referencing
    `implementation::api::f` would receive a privacy violation, while the path
    `api::f` would be allowed… When re-exporting a private item, it can be
    thought of as allowing the 'privacy chain' being short-circuited through the
    reexport instead of passing through the namespace hierarchy":
    <https://doc.rust-lang.org/reference/visibility-and-privacy.html>.

[^4]: blessed.rs — *Crates for experienced Rust developers*: no module-layout
    entry exists; the nearest recommendations are "Prefer Small Crates" adjacent
    advice and prelude conventions carried by individual libraries (checked
    2026-12-30): <https://blessed.rs/crates>.
