<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/scope-mut-to-construction.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Scope `let mut` to construction; keep the rest of the lifetime functional

> TL;DR: build the value inside a block whose `mut` binding cannot escape, and
> express the read-only remainder without mutation.

## Use when / avoid when

Use when:

- A value needs mutation only to be built — pushed into, sorted, field-by-field
  assembled — and is read-only for the rest of its scope; wrapping the
  construction in `let value = { let mut value = ..; value };` makes any later
  mutation a compiler error.
- A loop keeps a `mut` counter or accumulator that no later code reads — that is
  construction of a number, and adapters (`filter(..).count()`) build it without
  the binding.
- You would otherwise chain same-type `let x = ..; let x = ..;` shadowings
  purely to mutate during construction — the guide routes that case here, to the
  scoped-mutability block.

Avoid when:

- Mutation is the value's real job across the whole scope (an accumulator
  genuinely updated by several later stages) — a block that ends mid-work splits
  the logic for no safety gain.
- The construction is a single call — `Vec::new()` needs no ceremony; the block
  earns its indentation only when several mutations happen.

## Idiomatic

```rust
struct Manifest {
    files: Vec<String>,
}

impl Manifest {
    fn new() -> Self {
        Self { files: Vec::new() }
    }

    fn add(&mut self, file: &str) {
        self.files.push(file.to_string());
    }
}

fn main() {
    let manifest = {
        let mut manifest = Manifest::new();
        manifest.add("src/main.rs");
        manifest.add("src/lib.rs");
        manifest
    };

    let rust_files = manifest
        .files
        .iter()
        .filter(|f| f.ends_with(".rs"))
        .count();
    assert_eq!(rust_files, 2);
    println!("{rust_files} source files in a sealed manifest");
}
```

The guide's shape: the mutable declaration lives inside the block, the block
evaluates to it, and the outer binding is immutable — "forcing a compiler error
if this condition is broken in future." It also prescribes naming: keep the
inner (`mut`) and outer (immutable) declarations the *same name*, here
`manifest`, so the block reads as one construction, not two values. The counting
half of the rule is equally concrete — where mutation existed only to tally
iteration state, `filter(..).count()` produces the number with no `mut` binding
at all.

## Non-idiomatic

```rust
struct Manifest {
    files: Vec<String>,
}

impl Manifest {
    fn new() -> Self {
        Self { files: Vec::new() }
    }

    fn add(&mut self, file: &str) {
        self.files.push(file.to_string());
    }
}

fn main() {
    let mut manifest = Manifest::new();
    manifest.add("src/main.rs");
    manifest.add("src/lib.rs");

    manifest.add("scratch.tmp");

    let mut rust_files = 0;
    for file in &manifest.files {
        if file.ends_with(".rs") {
            rust_files += 1;
        }
    }
    assert_eq!(rust_files, 2);
    println!("{rust_files} source files, but anything could still push");
}
```

Worse: both `mut` bindings span the whole function. `manifest` is conceptually
finished after two lines, yet `scratch.tmp` slips in later and nothing objects —
the invariant "built, then read" exists only in the author's head. And
`rust_files` is a mutable loop variable whose every intermediate value is
meaningless; the guide's `filter(..).count()` form replaces the loop, the
counter, and the second `mut` with one immutable binding. Fewer live `mut`s at
any point is the readability win the rule states outright.

## Related

- [shadow-mut-as-immutable-after-setup](shadow-mut-as-immutable-after-setup.md) — the rebinding sibling
  (`let data = data;` after setup) for when the mutations are one line, not a
  block
- [prefer-iterator-adapters-over-loops](prefer-iterator-adapters-over-loops.md) — the general rule behind "keep the
  rest functional"; this note scopes the `mut`, that one removes the loop
- [populate-structs-in-field-order](populate-structs-in-field-order.md) — same chapter's construction discipline:
  how to fill the struct once you are inside the block
- [show-mutation-in-self-receiver](show-mutation-in-self-receiver.md) — the same visibility instinct on methods:
  keep `mut` exactly where change happens

## Sources

Upstream: <https://github.com/canonical/rust-best-practices>

- rust-best-practices — site/src/code-discipline.md ("Avoid loosely-scoped
  `let mut`"): scope mutable declarations to just where they are needed, forcing
  a compiler error if broken in future; same-name inner/outer declarations; the
  `num_spaces` counting loop recast as `filter(|c| *c == ' ').count()`; the
  "Shadowing" section routing same-scope construction-shadowing chains to this
  scoped-mutability pattern
