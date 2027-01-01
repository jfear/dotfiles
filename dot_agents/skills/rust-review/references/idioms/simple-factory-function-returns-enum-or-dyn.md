<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/simple-factory-function-returns-enum-or-dyn.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Use a plain factory function returning an enum or `Box<dyn Trait>` when the product choice is runtime input

> TL;DR: if a value — not a type parameter — decides which product to build, one
> `fn` with a conditional returning the enum or `Box<dyn Trait>` is the whole
> pattern; a creational trait (a trait whose method constructs the product)
> re-wraps the same `if` in ceremony.

## Use when / avoid when

Use a simple factory function when:

- The choice of product arrives as data at call time — a parsed flag, a config
  number, user input — as in design-patterns-rust's
  `create_button(random_number: f64) -> Box<dyn Button>`, which picks
  `TitleButton` or `IdButton` from a threshold.
- Consumers should hold only the shared behaviour: "encapsulating a creation
  logic inside of a method, while object utilization is being kept outside" —
  `render_dialog` never names a concrete button, it calls `button.render()`.
- The product family is small and creation is one decision: the pattern stays
  "Simple" precisely because "there is no inheritance and complex creational
  traits".

Avoid it when:

- The call site already knows the concrete product: construct directly or via
  the type's own associated constructor
  ([provide-new-associated-constructors](provide-new-associated-constructors.md)); erasing the concrete type to
  `Box<dyn Trait>` buys a vtable (the runtime dispatch table) for nobody
  ([prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md)).
- You own every variant and the set is closed: return the enum and keep static
  dispatch — the enum-vs-`dyn` decision is owned by
  [use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md).
- The factory needs many optional knobs (consider
  [config-struct-over-many-params](config-struct-over-many-params.md)) or must enforce construction invariants
  ([use-builder-for-complex-construction](use-builder-for-complex-construction.md)): a conditional returning a product
  is for *choosing*, not *assembling*.

## Idiomatic

```rust
trait Button {
    fn render(&self) -> String;
}

struct TitleButton {
    title: String,
}

impl TitleButton {
    fn new(title: &str) -> Self {
        Self {
            title: title.to_string(),
        }
    }
}

impl Button for TitleButton {
    fn render(&self) -> String {
        format!("'{}'", self.title)
    }
}

struct IdButton(u32);

impl Button for IdButton {
    fn render(&self) -> String {
        format!("Button #{}", self.0)
    }
}

/// The simple factory: just a function with a conditional.
fn create_button(random_number: f64) -> Box<dyn Button> {
    if random_number < 0.5 {
        Box::new(TitleButton::new("Submit"))
    } else {
        Box::new(IdButton(123))
    }
}

/// Utilization stays outside the factory: the dialog knows only the trait.
fn render_dialog(random_number: f64) -> String {
    let button = create_button(random_number);
    format!("--- Title ---\n{}\n-------------", button.render())
}

fn main() {
    assert!(render_dialog(0.3).contains("'Submit'"));
    assert!(render_dialog(0.6).contains("Button #123"));
}
```

## Non-idiomatic

```rust
trait Button {
    fn render(&self) -> String;
}

struct TitleButton(String);
struct IdButton(u32);

impl Button for TitleButton {
    fn render(&self) -> String {
        format!("'{}'", self.0)
    }
}

impl Button for IdButton {
    fn render(&self) -> String {
        format!("Button #{}", self.0)
    }
}

// A creational trait around a choice that is still made at runtime.
trait ButtonFactory {
    fn create(&self, random_number: f64) -> Box<dyn Button>;
}

struct RandomButtonFactory;

impl ButtonFactory for RandomButtonFactory {
    // The same conditional survives inside the impl, so the indirection
    // removed nothing.
    fn create(&self, random_number: f64) -> Box<dyn Button> {
        if random_number < 0.5 {
            Box::new(TitleButton("Submit".to_string()))
        } else {
            Box::new(IdButton(123))
        }
    }
}

// Consumers gain a type parameter just to be handed the `if`.
fn render_dialog<F: ButtonFactory>(factory: &F, random_number: f64) -> String {
    let button = factory.create(random_number);
    format!("--- Title ---\n{}\n-------------", button.render())
}

fn main() {
    assert!(render_dialog(&RandomButtonFactory, 0.3).contains("'Submit'"));
    assert!(render_dialog(&RandomButtonFactory, 0.6).contains("Button #123"));
}
```

Worse: three items — trait, factory struct, impl — where one function was the
pattern. The generic parameter `F` monomorphises `render_dialog` per factory — a
separate compiled copy per concrete factory type — yet nothing about the product
moved to compile time: `random_number` is still data, so the `if` still runs
inside `create`, and the call already goes through a vtable on the way to the
button anyway. design-patterns-rust sells the Simple factory exactly on this
point — "there is no inheritance and complex creational traits, thus it's the
Simple factory" — the trait shape is what you graduate to only when *the factory
itself* must vary polymorphically (a registry of factories, plugins); until then
it is the inheritance reflex the Rust idiom refuses. And if the
duplicated-conditional failure mode is what you see in your code — the same `if`
re-typed in several consumers — the fix is to extract the plain function, one
`create_button`, not to wrap it.

## Related

- [use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md) — the enum-vs-`dyn` call inside the
  return type: closed set you own, return the enum
- [prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) — when *not* to erase: this
  factory earns its `dyn` only because the product is runtime data
- [provide-new-associated-constructors](provide-new-associated-constructors.md) — static creation methods for the
  caller-known product; enum factories name the variants
- [keep-public-traits-object-safe](keep-public-traits-object-safe.md) — a `Box<dyn Button>` return type spends
  the trait's object safety
- [use-builder-for-complex-construction](use-builder-for-complex-construction.md) — assembling with validation and many
  knobs is a builder's job; the factory only chooses
- [config-struct-over-many-params](config-struct-over-many-params.md) — when the factory's own parameter list
  outgrows the choice

## Sources

Upstream: <https://github.com/RefactoringGuru/design-patterns-rust>

- design-patterns-rust — creational/simple-factory/README.md: "The Simple
  Factory pattern is just a function with a large conditional that based on
  parameters chooses which product to instantiate and then return"; "idea is
  encapsulating a creation logic inside of a method, while object utilization is
  being kept 'outside'"; "There is no inheritance and complex creational traits,
  thus it's the Simple factory"; `create_button` / `render_dialog` snippets and
  output
- design-patterns-rust — creational/simple-factory/main.rs:
  `fn create_button(random_number: f64) -> Box<dyn Button>` returning
  `TitleButton::new("Button")` or `IdButton::new(123)` by threshold;
  `render_dialog` consumes `button.render()` with no concrete type named
