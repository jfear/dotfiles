# Every public `fn` that can fail gets its `# Errors` / `# Panics` / `# Safety` section

> TL;DR: the failure contract is part of the API: a fallible public `fn`
> lists conditions under `# Errors`, a panicking one under `# Panics`, an
> `unsafe` one under `# Safety`; the first sentence stays one listing
> line. `missing_errors_doc` / `missing_panics_doc` (pedantic) and
> `missing_safety_doc` make omission a build warning.

## Use when / avoid when

Use when:

- Writing any public `fn` returning `Result`: one bullet per failure
  condition under `# Errors`, each variant an intra-doc link.
- Writing a public `fn` that can panic (indexing, division, `assert!`):
  `# Panics` names the condition and links the total alternative.
- Writing `unsafe fn`s: the `# Safety` section is the caller contract —
  its content is decided by
  [document-unsafe-preconditions](../idioms/document-unsafe-preconditions.md);
  this note requires the section to exist at all.

Avoid when:

- Private items: the sections pay on the public surface; inside a
  module, prose where needed is fine.
- Enumerating the transitive closure of dependency errors on a wrapper:
  document your own enum's meanings.

## Idiomatic

```rust
/// Why loading can fail.
pub enum LoadError {
    /// The file could not be read.
    Io,
}

/// Loads the config at `path`.
///
/// # Errors
///
/// Returns [`LoadError::Io`] if the file cannot be read.
///
/// # Panics
///
/// Panics if `path` is empty; name a file or pass a default.
pub fn load(path: &str) -> Result<String, LoadError> {
    assert!(!path.is_empty(), "path must name a file");
    std::fs::read_to_string(path).map_err(|_| LoadError::Io)
}

/// Reads the value behind a raw pointer.
///
/// # Safety
///
/// `ptr` must be non-null, aligned, point to an initialized `u32`, and
/// stay unmutated for the duration of the call.
pub unsafe fn read_flag(ptr: *const u32) -> u32 {
    // SAFETY: exactly the contract above, re-guaranteed by the caller.
    unsafe { *ptr }
}
```

## Non-idiomatic

```rust
/// Loads the config at `path`. This function is fallible and may also
/// panic depending on the input, neither written down, so every bug
/// report starts at zero.
pub fn load(path: &str) -> Result<String, String> {
    assert!(!path.is_empty());
    std::fs::read_to_string(path).map_err(|e| e.to_string())
}

/// Reads a value from a pointer.
pub unsafe fn read_flag(ptr: *const u32) -> u32 {
    unsafe { *ptr }
}
```

The second block fails three toolchain checks: `missing_safety_doc`,
plus, under pedantic, `missing_panics_doc` and `missing_errors_doc`. The
compiler proving "a section would fire" makes this policy, not taste —
levels go in `[workspace.lints.clippy]`
([keep-lint-policy-out-of-crate-source](../idioms/keep-lint-policy-out-of-crate-source.md)).

## Sources

- Reopens the corpus-cut `doc-section-headings-panics-errors`
  (`../idioms/`): the cut predated toolchain enforcement —
  `clippy::missing_errors_doc`/`missing_panics_doc` now make the
  headings checkable, which the cut's “doc trivia” verdict assumed
  would stay judgment.
- Adapted from leonardomso/rust-skills (MIT), rules `doc-errors-section`, `doc-panics-section`, `doc-safety-section`, `doc-first-sentence` — https://github.com/leonardomso/rust-skills
- rustdoc, how to write documentation — https://doc.rust-lang.org/rustdoc/how-to-write-documentation.html
