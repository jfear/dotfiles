<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/shadowing-discipline.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Shadow at most once per variable and never across unrelated types

> TL;DR: shadowing promises "same data, new clothes" — one type-changing shadow
> per variable (the conversion case), same-type chains unlimited, one level in
> contained scopes — and never shadow a type name.

## Use when / avoid when

Use when:

- Narrowing in a contained scope: `if let Some(config) = config { ... }` — the
  source's budget here is one level, keep the name, and don't shadow the inner
  binding again.
- Writing a conversion that takes ownership: destructure, transform, rebuild —
  `let port = port.parse()...` is "at most once per variable" and is the
  source's canonical conversion-function pattern.
- Chaining in the same scope with the same type (`let raw = raw.trim();`) —
  "there is no restriction placed on this"; but if the chain only mutates one
  value during construction, write the scoped-`mut` block or same-name rebind
  instead ([scope-mut-to-construction](scope-mut-to-construction.md),
  [shadow-mut-as-immutable-after-setup](shadow-mut-as-immutable-after-setup.md)).

Avoid when:

- A shadow would change the type again, or ping-pong it — one re-presentation
  still reads as the same data; a second stops meaning anything the name can
  carry ("never across unrelated types").
- Naming a type the name of an existing item — "Do not name-shadow with types":
  each value has exactly one possible type and representation, and a reader
  fooled by an alias "possibly many lines away" won't know they're wrong until
  something "seems impossible".

## Idiomatic

```rust
struct RawConfig {
    port: String,
}

struct Config {
    port: u16,
}

impl Config {
    fn from_raw(raw: RawConfig) -> Self {
        let RawConfig { port } = raw;
        let port = port.parse().expect("port must be numeric");
        Self { port }
    }
}

fn main() {
    let raw = RawConfig {
        port: "8080".to_string(),
    };
    let config = Some(Config::from_raw(raw));
    if let Some(config) = config {
        assert_eq!(config.port, 8080);
        println!("listening on {}", config.port);
    }
}
```

Both sanctioned shapes in one file. `from_raw` reproduces the source's
conversion pattern (there `let some_field = some_field.into();`): it takes
ownership, destructures, and lets `port` change type exactly once — same data,
new representation, shadow spent. `main` then *renames* on every concept change
(`raw` → `config`), and the contained-scope `if let` shadow keeps the name for
one level without shadowing again inside.

## Non-idiomatic

```rust
fn main() {
    let input = String::from(" 1024 ");
    let input = input.trim();
    let input: usize = input.parse().expect("a number");
    let input = input.to_string();
    let input = vec![input, "512".to_string()];
    let input = input.join(",");
    assert_eq!(input, "1024,512");
    println!("{input}");
}
```

Legal — and a moving target. Five shadows, every one of them changing the type:
`String → &str → usize → String → Vec<String> → String`. By the fourth binding
there is no way to know what `input` *is* without re-reading from the top, which
destroys the one thing shadowing is for: "highlighting that the 'same' data is
being processed". The budget exists because that claim degrades with each
re-presentation — one type change reads as a conversion, five read as five
unrelated values wearing one name (and two of them should have been separate
names anyway).

## Related

- [shadow-mut-as-immutable-after-setup](shadow-mut-as-immutable-after-setup.md) — the sanctioned same-type rebind
  whose only change is dropping `mut`; a different rule with the same
  name-discipline instinct
- [scope-mut-to-construction](scope-mut-to-construction.md) — what to write instead of a same-type shadow
  chain that is really construction
- [minimal-type-annotations](minimal-type-annotations.md) — same chapter: when a rebinding does need a type
  written down, write only what inference cannot decide

## Sources

Upstream: <https://github.com/canonical/rust-best-practices>

- rust-best-practices — site/src/code-discipline.md, "Shadowing": three cases
  and their budgets — contained scopes at most one level (`if let Some(x) = x`,
  and "the inner `foo` should not be shadowed"); same scope, same type
  unrestricted but redirected to the scoped-mutability pattern when it is really
  construction; same scope, changing type "at most once per variable", "commonly
  seen in conversion functions" (the `Store<New>::init` example destructures
  then writes `let some_field = some_field.into();`); "Do not name-shadow with
  types", because readers are "quietly fooled by a definition possibly many
  lines away which they did not read"
