# Declare the FFI boundary as `unsafe` in Rust 2024: `unsafe extern` and `#[unsafe(no_mangle)]`

> TL;DR: edition 2024 requires `unsafe extern "C" { }` for imports and
> `#[unsafe(no_mangle)]` / `#[unsafe(export_name = "...")]` for exports.
> The keyword adds no mechanism — it writes down the promise that was
> always load-bearing: these declarations match the foreign ABI, and
> these symbol names are unique in the binary.

## Use when / avoid when

Use when:

- Migrating to edition 2024: `cargo fix --edition` rewrites both forms
  mechanically; then review each imported item and decide whether it
  earns a `safe` qualifier (default `unsafe` — calls still need a block).
- Auditing exports: duplicate exported symbols make the linker silently
  keep one, possibly with a different signature — `#[unsafe(...)]`
  marks where that responsibility was accepted.
- Staying on an earlier edition: backport the spelling anyway; the
  `unsafe_attr_outside_unsafe` lint flags the bare forms.

Avoid when:

- Treating the annotation as containment or as a caller contract: it
  confines nothing. Where declarations *live* is decided by
  [contain-unsafe-in-minimal-module](../idioms/contain-unsafe-in-minimal-module.md);
  caller preconditions by
  [document-unsafe-preconditions](../idioms/document-unsafe-preconditions.md).

## Idiomatic

```rust
// The block-level `unsafe` asserts these signatures describe the
// foreign ABI faithfully.
unsafe extern "C" {
    /// Genuinely unsafe: the pointer must be NUL-terminated.
    pub unsafe fn strlen(s: *const std::ffi::c_char) -> usize;

    /// A pure query the library guarantees is safe to call.
    pub safe fn abi_version() -> u32;

    /// Statics are `unsafe` to read: no synchronization implied.
    pub unsafe static last_errno: std::ffi::c_int;
}

/// The exported side, likewise: symbol uniqueness is now visible.
#[unsafe(no_mangle)]
pub extern "C" fn plugin_init() -> u32 {
    1
}

fn main() {
    assert_eq!(plugin_init(), 1);
}
```

## Non-idiomatic

```rust,ignore
// The 2021 spelling: accepted before edition 2024, a hard error in it.
// Nothing tells a reviewer that this signature is an unverifiable
// promise about the outside world.
extern "C" {
    fn strlen(s: *const std::ffi::c_char) -> usize;
}

#[no_mangle]
pub extern "C" fn plugin_init() -> u32 {
    1
}

fn main() {
    let word = c"hi";
    assert_eq!(plugin_init(), 1);
    // Nothing checked that the declaration matches libc's `strlen`;
    // a mismatch is silent type-level UB.
    assert_eq!(unsafe { strlen(word.as_ptr()) }, 2);
}
```

Marking an imported item `safe` is the same kind of promise: if the
function is in fact unsafe to call, the annotation is unsound and the
compiler will not object. Code generators moved with the edition —
recent bindgen versions emit `unsafe extern` — regenerate rather than
hand-patch.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rules `unsafe-extern-block`, `unsafe-no-mangle-unsafe` — https://github.com/leonardomso/rust-skills
- Rust 2024 edition guide, unsafe attributes and unsafe extern blocks — https://doc.rust-lang.org/edition-guide/rust-2024/unsafe-op-in-unsafe-attr.html
