<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/model-optional-arguments-with-builders-or-options.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Model optional arguments with builders or `Option<T>` params, not trait-per-arity overloading

> TL;DR: Rust has no default arguments — name the optional value: one
> `Option<T>` parameter for one option, builder setters for many; the
> trait-per-arity trick (one trait per argument count) compiles but costs
> callers their call site.

## Use when / avoid when

Use `Option<T>` / builders when:

- A function has one or two optional arguments: an `Option<T>` parameter keeps
  one method, one name, and forces the caller to write `None` explicitly — the
  optionality is in the signature, not inferred from a second overload.
- Optional arguments multiply or need validation before the work happens:
  graduate to a builder whose setters each name one argument
  ([use-builder-for-complex-construction](use-builder-for-complex-construction.md)).
- The API will grow: adding one `Option<U>` parameter is a single, local edit,
  while each new optional dimension can double the trait-per-arity surface.

Know the alternative exists when:

- idiomatic-rust-book ch05 codes trait-per-arity as a technique worth knowing:
  `trait First { fn name(&self) }` and `trait Second { fn name(&self, ..) }`
  implemented on one struct, with generic shims
  (`fn get_name_from_first<T: First>`) doing the calling. Its fair niche: two
  arities of the same method *behind a generic bound* — trait methods cannot
  have default parameters, and adding one to a trait is a breaking change, so
  per-arity traits are a way to expose a short and a long form while callers
  already dispatch through bounds.
- The callers are your own generic code with a single trait bound in scope;
  application-level callers are exactly where the trick fails (below).

## Idiomatic

```rust
struct Container {
    name: String,
}

impl Container {
    // One method, one named optional argument.
    fn describe(&self, prefix: Option<&str>) -> String {
        match prefix {
            Some(prefix) => format!("{prefix} {}", self.name),
            None => self.name.clone(),
        }
    }
}

fn main() {
    let container = Container {
        name: String::from("Henry"),
    };
    assert_eq!(container.describe(None), "Henry");
    assert_eq!(container.describe(Some("mr")), "mr Henry");
}
```

## Non-idiomatic

```rust
struct Container {
    name: String,
}

// The book's own naming: arity, not meaning.
trait First {
    fn describe(&self) -> String;
}

trait Second {
    fn describe(&self, prefix: &str) -> String;
}

impl First for Container {
    fn describe(&self) -> String {
        self.name.clone()
    }
}

impl Second for Container {
    fn describe(&self, prefix: &str) -> String {
        format!("{prefix} {}", self.name)
    }
}

// Why shims exist: a plain `container.describe(..)` is ambiguous (E0034)
// once both traits are in scope, so each "overload" gets a bound function.
fn describe_short<T: First>(container: &T) -> String {
    container.describe()
}

fn describe_prefixed<T: Second>(container: &T, prefix: &str) -> String {
    container.describe(prefix)
}

fn main() {
    let container = Container {
        name: String::from("Henry"),
    };
    assert_eq!(describe_short(&container), "Henry");
    assert_eq!(describe_prefixed(&container, "mr"), "mr Henry");
}
```

Legal, and still worse at every call site. The ergonomic call the overloading
was for cannot be written: with both traits in scope, `container.describe()` is
rejected as E0034, "multiple applicable items in scope" — so every convenience
must be rewrapped in a generic shim (the book's own `get_name_from_first` /
`get_name_from_second`) or spelled in UFCS form (`First::describe(&container)`).
The trait names carry arity, not meaning: `First` and `Second` never tell the
reader what the extra argument *is*, while `prefix: Option<&str>` is
self-documenting. And the surface grows combinatorially: a second optional
argument means more traits, one per arity subset you choose to support.

The other position, fairly stated: idiomatic-rust-book ch05 presents the
technique straight — its `optional-arguments` crate is complete working code,
not a cautionary tale — and the language facts behind it are real: Rust has
neither default nor optional parameters on inherent methods without an `Option`
in sight, and a trait method cannot gain a parameter without breaking every impl
and caller. Where a library genuinely wants one trait shape for "describe-able"
and another for "describe-able-with-prefix", per-arity traits express that split
in the type system itself. But the same chapter's own builder and fluent-builder
crates are how the book (and every other source in this corpus) models optional
*construction* arguments, and mainstream call-site ergonomics — one name, named
arguments, `None` written explicitly — is what settles it: overload-by-arity is
a technique to recognise, not an API to ship.

## Related

- [use-builder-for-complex-construction](use-builder-for-complex-construction.md) — the builder side of the same
  answer, for when optionals multiply
- [builder-setters-consume-self](builder-setters-consume-self.md) — the setter machinery that replaces a
  `Second` trait, one named method per optional part
- [hide-builder-constructor-behind-type-builder](hide-builder-constructor-behind-type-builder.md) — how the builder-based
  answer is exposed once chosen
- [replace-bool-params-with-named-types](replace-bool-params-with-named-types.md) — the same name-the-argument instinct
  applied to `bool` flags
- [config-struct-over-many-params](config-struct-over-many-params.md) — the third option: one `Options` struct
  parameter

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book>

- idiomatic-rust-book — ch05/optional-arguments/src/main.rs: the technique
  itself — `First`/`Second` traits give `Container` two arities of `name`,
  reached only through the generic shims `get_name_from_first` /
  `get_name_from_second`
- idiomatic-rust-book — ch05/builder/src/main.rs and
  ch05/fluent-builder/src/main.rs (the same chapter's mainstream side): optional
  parts accumulated as builder state and consumed in `build()` — the shape the
  rest of the corpus uses for optional construction arguments
