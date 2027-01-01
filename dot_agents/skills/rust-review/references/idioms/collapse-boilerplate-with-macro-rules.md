<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/collapse-boilerplate-with-macro-rules.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Reach for `macro_rules!` only after functions and traits fail to remove the repetition

> TL;DR: the idiomatic-rust-book's ordering is functions, then traits, then
> macros — a macro is justified only where the repetition uses material no
> function or trait can abstract over: names chosen at the call site, syntax
> categories (e.g. expression vs statement) instead of values, whole generated
> types, or tokens that must stay unevaluated.

## Use when / avoid when

Use a macro (`macro_rules!`, a compile-time code template that expands at each
call site) when the repetition is over something the type system cannot
parameterize:

- Method or type names are part of the repetition: the builder chapter's
  `accessor!` generates `fn make(&self) -> &String` and friends, each method
  *named* after a field — a function cannot pick the name of the thing it
  defines.
- Arguments are syntax, not values: the macros chapter's `print_what_it_is!` has
  separate arms for an expression versus a statement, and `var_print!` prints
  each variable's own name via `stringify!` beside its value.
- The repetition generates types themselves: `dog_struct!(Labrador)` emits a
  struct, its constructor, and its trait impl at once, with the type name as the
  macro parameter.
- Laziness is required: a macro sees token streams, so arguments can go
  unevaluated (the `format!` inside `special_println!` never touches its
  arguments as values). Hygiene — a macro's locals, labels, and `$crate` paths
  not colliding with the caller's — is a safety property `macro_rules!`
  provides, not a reason to write one: none of the book's macros exists
  *because* of hygiene.

Reach for a function or trait first when:

- The repeated code has the same name and differs only in runtime values — that
  is a plain `fn`, type-checked at its definition instead of at every expansion.
- The repetition is shared behavior across types — a trait, with a default
  method when there is a skeleton to hand down.
- The repetition is construction — the builder chapter's own answer is the
  `Builder`/`Buildable` traits, and its `accessor!` macro only shows up for the
  scaffolding the traits left over.
- A would-be macro takes every argument as a value of known type: then it is a
  badly-typed function that re-evaluates its arguments once per occurrence and
  loses completion and borrow-checking at the definition site.

## Idiomatic

```rust
// Tried first: no `fn` stands in for these bodies — each accessor is
// *named* at the call site, and no trait default method can reach a
// private field by a name it does not know. Only this slice of the
// repetition genuinely needs a macro: minimal, two arms, defined before
// use.
#[derive(Debug)]
pub struct Bicycle {
    make: String,
    color: String,
    size: u8,
}

macro_rules! accessor {
    ($name:ident, &$ret:ty) => {
        pub fn $name(&self) -> &$ret {
            &self.$name
        }
    };
    ($name:ident, $ret:ty) => {
        pub fn $name(&self) -> $ret {
            self.$name
        }
    };
}

impl Bicycle {
    // The reference arm must come first: `&String` would also match a
    // bare `$ret:ty`, so arm order carries meaning in a macro.
    accessor!(make, &String);
    accessor!(color, &String);
    accessor!(size, u8);

    // Anything a function *can* do still does it the ordinary way: the
    // macro collapsed the identical shape, not the computed method.
    pub fn frame(&self) -> String {
        format!("{} {}cm", self.make, self.size)
    }
}

fn main() {
    let bike = Bicycle {
        make: "Huffy".into(),
        color: "red".into(),
        size: 46,
    };
    assert_eq!(bike.make(), "Huffy");
    assert_eq!(bike.color(), "red");
    assert_eq!(bike.size(), 46);
    assert_eq!(bike.frame(), "Huffy 46cm");
    println!("{bike:?}");
}
```

## Non-idiomatic

```rust
// The same API hand-copied. Legal, compiles, and exactly the repetition
// the rule says to collapse once a function and a trait have been ruled
// out: three copies of one shape, each one a place a rename must be
// remembered.
#[derive(Debug)]
pub struct Bicycle {
    make: String,
    color: String,
    size: u8,
}

impl Bicycle {
    pub fn make(&self) -> &String {
        &self.make
    }

    pub fn color(&self) -> &String {
        &self.color
    }

    pub fn size(&self) -> u8 {
        self.size
    }

    pub fn frame(&self) -> String {
        format!("{} {}cm", self.make, self.size)
    }
}

fn main() {
    let bike = Bicycle {
        make: "Huffy".into(),
        color: "red".into(),
        size: 46,
    };
    assert_eq!(bike.make(), "Huffy");
    assert_eq!(bike.color(), "red");
    assert_eq!(bike.size(), 46);
    assert_eq!(bike.frame(), "Huffy 46cm");
    println!("{bike:?}");
}
```

Worse: the identical shape is typed three times — same body modulo names — so
the DRY violation is visible in the API itself, and renaming `make` becomes an
audit of every copy. The other side of the same rule matters just as much: do
not jump *past* functions and traits into a macro. A macro matches token
patterns and expands before type checking, so a mistake moves from the
definition to every call site's expansion, arguments are re-evaluated once per
occurrence in the body, and the compiler's help degrades. The book demonstrates
the ordering in its own structure: construction repetition goes to
`Builder`/`Buildable` traits, shared behavior goes to trait defaults, and
`macro_rules!` is kept for what remains — call-site names (`accessor!`),
syntactic categories (`print_what_it_is!`'s expr-vs-statement arms), string
echoes of identifiers (`var_print!`), and whole generated types (`dog_struct!`).
When a `macro_rules!` takes nothing but typed values, it has skipped the steps
that came before it.

## Related

- [use-builder-for-complex-construction](use-builder-for-complex-construction.md) — what the same chapter builds for
  construction repetition before any macro appears
- [render-template-method-as-default-trait-method](render-template-method-as-default-trait-method.md) — the trait step of the
  ordering: shared skeletons as default methods, not generated code
- [express-problems-as-mini-language](express-problems-as-mini-language.md) — when the repeated shapes grow into a
  real grammar, the fix is a language, not more macro arms

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book> ,
<https://doc.rust-lang.org/reference/macros-by-example.html>

- idiomatic-rust-book — ch05/macros/src/main.rs: `print_what_it_is!` with
  separate arms for expression/statement/both; `special_println!` forwarding a
  token tree to `format!`; `var_print!` with `stringify!`/`concat!` printing
  identifier names; `dog_struct!` generating struct, constructor, and `Dog` impl
  with the type name as parameter (`dog_struct!(Labrador)`)
- Rust Reference — macros-by-example § Hygiene: `macro_rules!` hygiene covers
  local variables, labels, and paths written as `$crate::…`; the ch05 examples
  contain no macro whose *reason to exist* is hygiene — `special_println!` earns
  its keep by forwarding untouched token trees to `format!`
- idiomatic-rust-book — ch05/builder/src/main.rs: `Buildable`/`Builder` traits
  carrying the construction repetition, with `accessor!` (reference and value
  arms) and `with_str!`/`with!` generating per-field methods by identifier — the
  leftover scaffolding where only a macro can name what it defines
