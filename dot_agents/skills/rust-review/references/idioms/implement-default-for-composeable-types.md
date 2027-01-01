<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/implement-default-for-composeable-types.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Implement `Default` so `..Default::default()` and `*_or_default` compose

> TL;DR: `Default` is composition plumbing, not a nicety — derive it (or hand
> write it) whenever an honest empty value exists, and the rest of the language
> starts handing your type empty values: struct-update syntax
> (`..Default::default()` literal form), `unwrap_or_default`, defaulting
> containers.

## Use when / avoid when

Use `Default` when:

- You define a data record whose fields are all `Default` themselves: one
  `#[derive(Default)]` is the whole constructor, and the patterns book's
  `MyConfiguration` example builds the same value twice — mutated after
  `MyConfiguration::default()`, and partial-initialised with
  `..Default::default()` — asserting equality.
- You want the type usable where an empty value is *asked for generically*: the
  patterns book's `default` idiom names `Option::unwrap_or_default()` as such a
  consumer, and containers (`Cow`, `Box`, `Arc`) supply `Default` for contained
  `Default` types automatically.
- You are weighing whether the derive is worth it: "the more types implement
  `Default`, the more useful it becomes" — the payoff compounds across crates,
  since containers and combinators pick your impl up.

Avoid (or hand-write carefully) when:

- There is no honest empty value for the type — a fabricated one is worse than
  none; force the caller to decide ([prefer-default-over-zero-arg-new](prefer-default-over-zero-arg-new.md),
  [config-struct-over-many-params](config-struct-over-many-params.md)).
- Several different values could each be "the default": constructors can be many
  and named, "but there can only be one `Default` implementation per type" —
  extra starting points belong in named constructors
  ([provide-new-associated-constructors](provide-new-associated-constructors.md)).
- Some field is not `Default`: the derive silently stops being possible, so
  hand-write `default()` with a considered empty value or leave the trait off.

## Idiomatic

```rust
#[derive(Debug, Default, PartialEq)]
struct SyncConfig {
    // `Option` defaults to `None`, `Vec` to empty, `bool` to `false`: when
    // every field obeys, one attribute is the whole constructor.
    root: Option<String>,
    excludes: Vec<String>,
    dry_run: bool,
}

fn main() {
    // The empty value, spelled by the trait.
    let base = SyncConfig::default();

    // Partial initialisation: name the knobs you care about, take the rest
    // from `Default` — the book's mutated `conf` and struct-update `conf1`
    // are equal for exactly this reason.
    let conf = SyncConfig {
        dry_run: true,
        ..SyncConfig::default()
    };
    assert!(conf.dry_run);
    assert_eq!(conf.root, None);

    // Generic contexts can ask for the empty value: `unwrap_or_default`
    // works through the trait, which is what a `new()` can never be.
    let from_missing = Option::<SyncConfig>::None.unwrap_or_default();
    assert_eq!(from_missing, base);

    // Containers follow: Box (and Arc, Cow) default their contents.
    let boxed = Box::<SyncConfig>::default();
    assert_eq!(*boxed, base);
}
```

## Non-idiomatic

```rust
#[derive(Debug, PartialEq)]
struct SyncConfig {
    root: Option<String>,
    excludes: Vec<String>,
    dry_run: bool,
}

fn main() {
    // No `Default`: "empty" is re-typed by hand at every construction site.
    let mut conf = SyncConfig {
        root: None,
        excludes: Vec::new(),
        dry_run: false,
    };
    conf.dry_run = true;

    let spelled_again = SyncConfig {
        root: None,
        excludes: Vec::new(),
        dry_run: false,
    };
    let maybe: Option<SyncConfig> = None;
    let conf2 = maybe.unwrap_or(spelled_again);
    // The restated empty is a fresh one: it matches the pre-update state,
    // never the value actually in use.
    assert!(!conf2.dry_run);
    assert!(conf.dry_run);
}
```

Worse: every site that wants "an empty one" restates the entire field list —
twice in this small file — and the generic routes (a `Box::default()`, an
`unwrap_or_default()`, a helper generic in `T: Default`) are simply closed: the
trait does not exist for this type, and Rust "cannot abstract over 'everything
that has a `new()` method'" — the stated reason `Default` was conceived. The
hand-typed empty values are knowledge duplicated without a contract: the moment
a fourth field lands, each literal must be found and extended with the right
"empty", while derived `Default` absorbs it in one place and
`..Default::default()` literals at call sites keep compiling. A private helper
(`fn empty_config()`) recovers the spelling locally but not the generic half —
generic code asks traits for emptiness, not another crate's free functions.

## Related

- [prefer-default-over-zero-arg-new](prefer-default-over-zero-arg-new.md) — the contested naming choice this
  composition payoff argues
- [provide-new-associated-constructors](provide-new-associated-constructors.md) — many named constructors are allowed,
  exactly one `Default` is not
- [config-struct-over-many-params](config-struct-over-many-params.md) — the deliberate no-`Default` exception: a
  config's defaults are the caller's policy
- [derive-common-traits-on-data-types](derive-common-traits-on-data-types.md) — `Default` rides in the eager derive
  batch on the no-orphans argument
- [construct-empty-vec-with-new](construct-empty-vec-with-new.md) — the same empty value with two spellings
  (`Vec::new` / `Vec::default`) and the style rule picking one

## Sources

Upstream: <https://github.com/rust-unofficial/patterns>

- patterns — src/idioms/default.md: `Default` exists because Rust "cannot
  abstract over 'everything that has a `new()` method'"; consumers include
  generic types such as `Option::unwrap_or_default()`; containers `Cow`, `Box`,
  `Arc` implement `Default` for contained `Default` types, and "the more types
  implement `Default`, the more useful it becomes"; constructors take multiple
  arguments while `default()` takes none, and "there can only be one `Default`
  implementation per type"; the `MyConfiguration` example — derived `Default`
  over `Option<PathBuf>`/`Vec<PathBuf>`/`Duration`/`bool`, with the mutated
  `conf` asserted equal to the `..Default::default()` `conf1`
