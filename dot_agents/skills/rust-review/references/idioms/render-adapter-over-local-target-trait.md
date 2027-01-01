<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/render-adapter-over-local-target-trait.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Render Adapter as an impl of your local target trait over the foreign type

> TL;DR: the client demands one local trait; write a thin wrapper that owns the
> adaptee (the foreign type being wrapped) and implements that trait, converting
> per method — never fork the client over the adaptee's shape, and never edit a
> foreign crate.

## Use when / avoid when

Use when:

- Client code is written against a local interface and some value doesn't
  implement it — design-patterns-rust's setup: a `fn call(target: impl Target)`
  can't accept the `SpecificTarget` whose method is named `specific_request`, so
  `TargetAdapter` implements `Target` over it.
- Swapping a dependency (math library, logger, wire format) must not rename
  every call site: Design Patterns and Best Practices in Rust (DPBP) ch6/ch8
  wrap the "external library" behind a local `ScientificOperations` trait, so
  degree/radian conversion lives in the adapter's `sin`/`cos`/`tan` and nowhere
  else.
- The adaptation is structural, not behavioral: you are translating names,
  units, argument shapes, or error conventions, not adding cross-cutting work.

Avoid when:

- You own the type and only its methods are inconvenient — extend the interface
  with a local extension trait instead of inventing a wrapper
  ([extend-foreign-types-via-extension-traits](extend-foreign-types-via-extension-traits.md)).
- The wrapper would forward every method unchanged — that is decoration or
  proxying with no adaptation; see [render-decorator-as-wrapping-impl](render-decorator-as-wrapping-impl.md) and
  [gate-service-with-proxy-same-trait](gate-service-with-proxy-same-trait.md).
- Both interfaces are yours and stable enough to change — fix one signature
  rather than carry a permanent shim.

## Idiomatic

```rust
// The client knows exactly one thing: the local Target trait. design-patterns-rust's
// module split (target.rs, adaptee.rs, adapter.rs) is inlined as mods here —
// the idiom is the shape, not the filesystem.
mod target {
    pub trait Target {
        fn request(&self) -> String;
    }

    /// The client: operates over the interface only.
    pub fn call(target: &dyn Target) -> String {
        format!("'{}'", target.request())
    }
}

mod vendor {
    pub struct SpecificTarget;

    impl SpecificTarget {
        pub fn specific_request(&self) -> String {
            ".tseuqer cificepS".into()
        }
    }
}

mod adapter {
    use super::target::Target;
    use super::vendor::SpecificTarget;

    pub struct TargetAdapter {
        adaptee: SpecificTarget,
    }

    impl TargetAdapter {
        pub fn new(adaptee: SpecificTarget) -> Self {
            Self { adaptee }
        }
    }

    impl Target for TargetAdapter {
        fn request(&self) -> String {
            self.adaptee.specific_request().chars().rev().collect()
        }
    }
}

fn main() {
    let adapter = adapter::TargetAdapter::new(vendor::SpecificTarget);
    assert_eq!(target::call(&adapter), "'Specific request.'");
    println!("the client sees only Target");
}
```

The target trait lives beside the client (in DPBP's case `ScientificOperations`
is declared in the calculator's own `adapter.rs`), so the wrapper's only job is
`impl Target for TargetAdapter` — translate per method and delegate. Because the
trait is local, no orphan-rule gymnastics are needed — you can implement a trait
only when the trait or the type is defined in your crate
([implement-from-and-tryfrom-not-into](implement-from-and-tryfrom-not-into.md) applies the same "own one side" rule to
conversions). Taking `&dyn Target` in the client is the
heterogeneous-collections move ([use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md));
design-patterns-rust's `impl Target` form works identically for a single value.

## Non-idiomatic

```rust
mod vendor {
    pub struct SpecificTarget;

    impl SpecificTarget {
        pub fn specific_request(&self) -> String {
            ".tseuqer cificepS".into()
        }
    }
}

// No target trait: every client function is forked onto the concrete adaptee
// and repeats the conversion by hand.
fn call_vendor_directly(adaptee: &vendor::SpecificTarget) -> String {
    format!("'{}'", adaptee.specific_request().chars().rev().collect::<String>())
}

fn describe_vendor(adaptee: &vendor::SpecificTarget) -> String {
    format!("vendor says {}", adaptee.specific_request().chars().rev().collect::<String>())
}

fn main() {
    let adaptee = vendor::SpecificTarget;
    assert_eq!(call_vendor_directly(&adaptee), "'Specific request.'");
    assert_eq!(describe_vendor(&adaptee), "vendor says Specific request.");
    println!("two clients, two copies of the same conversion");
}
```

Worse: it runs — and no fix can ever stay in one place. The reversal (DPBP's
degree-to-radian conversion, a `Result` convention translation) is pasted into
every consumer, so an adaptee change is an N-site edit, and no client can be
handed a value that implements the interface rather than *the* vendor type —
heterogeneous storage is impossible. The wrapper is one struct and one `impl`;
skipping it saves those twenty lines now and spends them at every call site
forever.

## Related

- [extend-foreign-types-via-extension-traits](extend-foreign-types-via-extension-traits.md) — the lighter cousin: add
  methods to a type you can name, instead of wrapping it
- [render-decorator-as-wrapping-impl](render-decorator-as-wrapping-impl.md) — same wrapper mechanic, different job:
  decorator keeps the interface's meaning and adds behavior
- [gate-service-with-proxy-same-trait](gate-service-with-proxy-same-trait.md) — wrapper that gates rather than
  translates
- [use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md) — why the target wants to be a trait
  at all
- [keep-public-traits-object-safe](keep-public-traits-object-safe.md) — the target trait must stay object-safe if
  clients take `&dyn Target`
- [prefer-methods-over-free-functions](prefer-methods-over-free-functions.md) — once the impl exists, the client
  calls methods through the trait, not per-vendor free functions

## Sources

Upstream: <https://github.com/RefactoringGuru/design-patterns-rust> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- design-patterns-rust — structural/adapter/README.md with
  target.rs/adaptee.rs/adapter.rs/main.rs: "the `trait SpecificTarget` is
  incompatible with a `call` function which accepts `trait Target` only";
  `TargetAdapter` owns the `SpecificTarget` and its
  `impl Target for TargetAdapter` reverses `specific_request()` — the adaptation
  comment is in the source.
- Design-Patterns-and-Best-Practices-in-Rust —
  ch6/correct-calculator/src/adapter.rs: local `ScientificOperations` trait;
  `ExternalLibraryAdapter` wraps the (hypothetical) external library and does
  angle conversion in a private `convert_angle`; two further adapters,
  `ScientificFunctionExpression` (operations → `Expression`) and
  `ExpressionScientificAdapter` (expressions → operations), show the target
  trait can sit on either side.
- Design-Patterns-and-Best-Practices-in-Rust —
  ch8/correct-calculator/src/adapter.rs: the slimmer rewrite of the same pattern
  — `ScientificOperations: Send + Sync` and `ExternalLibraryAdapter`
  implementing it via `to_radians()`, proving the adapter is one impl block once
  the target trait is local.
