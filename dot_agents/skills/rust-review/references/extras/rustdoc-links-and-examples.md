# Link with intra-doc syntax, run every example, and alias the names users expect

> TL;DR: write `[Type]` and `[`Type::method`]`, not backticked prose —
> rustdoc *checks* intra-doc links at build time. Runnable `# Examples`
> propagate with `?`, never `unwrap()`; `#[doc(alias = "...")]` catches
> names importers arrive with; `#![doc = include_str!("../README.md")]`
> makes README and crate-root doc one file.

## Use when / avoid when

Use when:

- Naming any item in a doc comment: `[Queue]`, `[Queue::pop]`,
  `[text](Self::method)`; broken links warn at `cargo doc` time.
- Writing `# Examples`: `?` with a hidden wrapper
  (`# fn main() -> Result<(), Box<dyn std::error::Error>> {`) fails the
  doctest with the real error.
- Shipping names sibling ecosystems search for (`erase`, `delete`): rustdoc search and, since Rust 1.99, rustc suggestions follow `doc(alias)`.
- Writing the crate root: `include_str!` plus `readme = "README.md"`;
  tag non-Rust README blocks so rustdoc leaves them out of doctests.

Avoid when:

- Aliasing every synonym: aliases are for names real callers reach for,
  and they never create the name — the alias still does not compile.

## Idiomatic

````rust
/// A FIFO; [`Queue::pop`] consumes, [`std::collections::VecDeque`] is unbounded.
#[derive(Default)]
#[doc(alias = "deque")]
pub struct Queue(Vec<String>);
impl Queue {
    /// Appends `msg`.
    ///
    /// # Examples
    ///
    /// ```
    /// # fn main() -> Result<(), Box<dyn std::error::Error>> {
    /// let mut q = Queue::default();
    /// q.push("deploy");
    /// assert_eq!(q.pop().ok_or("empty queue")?, "deploy");
    /// # Ok(())
    /// # }
    /// ```
    pub fn push(&mut self, msg: &str) {
        self.0.push(msg.to_owned());
    }
    /// The counterpart of [`Queue::push`].
    pub fn pop(&mut self) -> Option<String> {
        (!self.0.is_empty()).then(|| self.0.remove(0))
    }
}
````

## Non-idiomatic

````rust
/// A queue. See the `push` method and `VecDeque` in std — backticks
/// resolve nothing, and the doc build cannot notice a rename.
#[derive(Default)]
pub struct Queue(Vec<String>);
impl Queue {
    /// Pushes a message.
    ///
    /// # Examples
    ///
    /// ```
    /// let mut q = Queue::default();
    /// q.push("deploy");
    /// assert!(q.pop().unwrap().starts_with("de")); // teaches `unwrap()`
    /// ```
    pub fn push(&mut self, msg: &str) {
        self.0.push(msg.to_owned());
    }

    pub fn pop(&mut self) -> Option<String> {
        (!self.0.is_empty()).then(|| self.0.remove(0))
    }
}
````

Worse: the hand-written `//!` front page *and* README that the missing
`include_str!` implies — those two drift, by construction.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rules `doc-intra-links`, `doc-examples-section`, `doc-question-mark`, `doc-alias-suggestions`, `doc-crate-readme` — https://github.com/leonardomso/rust-skills
- rustdoc book, documentation links — https://doc.rust-lang.org/rustdoc/write-documentation/documentation-links.html
