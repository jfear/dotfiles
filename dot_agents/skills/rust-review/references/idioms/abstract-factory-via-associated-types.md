<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/abstract-factory-via-associated-types.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Express product families as a factory trait with associated types; `Box<dyn>` only for runtime families

> TL;DR: one `impl` of `trait GuiFactory { type B: Button; type C: Checkbox; }`
> ties a family together so callers cannot mix products and generic clients need
> no vtable (the runtime method-dispatch table); erase the factory behind `dyn`
> only when the concrete family is picked at runtime.

## Use when / avoid when

Use the associated-type factory when:

- Products must vary *together*: the pattern "solves the problem of creating
  entire product families without specifying their concrete classes" — a GUI
  theme ships its button and checkbox as one unit,
  Design-Patterns-and-Best-Practices-in-Rust ch5's scientific calculator changes
  its number type at the same time it grows its operator set with functions.
- Client code should name no product: "most of the `app` code doesn't depend on
  specific types of GUI elements", so `fn render(factory: impl GuiFactory)` is
  written once against the trait.
- The family is chosen where the type is known — the README's `render` is a
  generic call, which "allow[s] the compiler to create a code that does NOT
  require dynamic dispatch in runtime".

Avoid when:

- The concrete factory is not a compile-time fact — configuration or environment
  picks it: then "is should be implemented using `Box` pointers", the
  `GuiFactoryDynamic` variant whose methods return `Box<dyn Button>`
  ([prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md)).
- There is only one product, not a family — a factory method or a plain factory
  function is the smaller shape ([factory-method-as-default-trait-method](factory-method-as-default-trait-method.md),
  [simple-factory-function-returns-enum-or-dyn](simple-factory-function-returns-enum-or-dyn.md)).
- The "family" is really independent knobs whose choices never co-vary — one
  trait bundling them into associated types would be ceremony.

## Idiomatic

The source keeps `gui`, `windows-gui` and `macos-gui` in separate crates; the
filesystem carries none of the idiom, so the block is one file with the same
trait split.

```rust
trait Button {
    fn press(&self) -> String;
}

trait Checkbox {
    fn switch(&self) -> String;
}

// Abstract Factory via associated types: one impl pins a whole family.
trait GuiFactory {
    type B: Button;
    type C: Checkbox;

    fn create_button(&self) -> Self::B;
    fn create_checkbox(&self) -> Self::C;
}

struct WindowsFactory;
struct WindowsButton;
struct WindowsCheckbox;

impl Button for WindowsButton {
    fn press(&self) -> String {
        "windows button pressed".to_string()
    }
}

impl Checkbox for WindowsCheckbox {
    fn switch(&self) -> String {
        "windows checkbox switched".to_string()
    }
}

impl GuiFactory for WindowsFactory {
    type B = WindowsButton;
    type C = WindowsCheckbox;

    fn create_button(&self) -> WindowsButton {
        WindowsButton
    }

    fn create_checkbox(&self) -> WindowsCheckbox {
        WindowsCheckbox
    }
}

struct MacFactory;
struct MacButton;
struct MacCheckbox;

impl Button for MacButton {
    fn press(&self) -> String {
        "mac button pressed".to_string()
    }
}

impl Checkbox for MacCheckbox {
    fn switch(&self) -> String {
        "mac checkbox switched".to_string()
    }
}

impl GuiFactory for MacFactory {
    type B = MacButton;
    type C = MacCheckbox;

    fn create_button(&self) -> MacButton {
        MacButton
    }

    fn create_checkbox(&self) -> MacCheckbox {
        MacCheckbox
    }
}

// The client depends on the factory trait alone, not on any product type.
fn render(factory: impl GuiFactory) -> String {
    format!(
        "{} | {}",
        factory.create_button().press(),
        factory.create_checkbox().switch()
    )
}

fn main() {
    assert_eq!(
        render(WindowsFactory),
        "windows button pressed | windows checkbox switched"
    );
    assert_eq!(render(MacFactory), "mac button pressed | mac checkbox switched");
    println!("one impl per family; the client names no product");
}
```

Each `impl GuiFactory` fixes `B` and `C` *together*, so a caller cannot ask
Windows for its button and Mac for its checkbox — mixing would need two factory
values and the trait bound would force which one answers.
`render(WindowsFactory)` monomorphizes (one specialized copy of `render` per
concrete factory): no `Box`, no vtable anywhere, the README's static-dispatch
claim in executable form. The product method bodies return strings instead of
printing only so the family pairing can be asserted.

## Non-idiomatic

```rust
// No factory trait: a tag parameter per creation call.
trait Button {
    fn press(&self) -> String;
}

trait Checkbox {
    fn switch(&self) -> String;
}

struct WindowsButton;
struct WindowsCheckbox;
struct MacButton;
struct MacCheckbox;

impl Button for WindowsButton {
    fn press(&self) -> String {
        "windows button pressed".to_string()
    }
}

impl Checkbox for WindowsCheckbox {
    fn switch(&self) -> String {
        "windows checkbox switched".to_string()
    }
}

impl Button for MacButton {
    fn press(&self) -> String {
        "mac button pressed".to_string()
    }
}

impl Checkbox for MacCheckbox {
    fn switch(&self) -> String {
        "mac checkbox switched".to_string()
    }
}

#[derive(Clone, Copy)]
enum Platform {
    Windows,
    Macos,
}

fn create_button(platform: Platform) -> Box<dyn Button> {
    match platform {
        Platform::Windows => Box::new(WindowsButton),
        Platform::Macos => Box::new(MacButton),
    }
}

fn create_checkbox(platform: Platform) -> Box<dyn Checkbox> {
    match platform {
        Platform::Windows => Box::new(WindowsCheckbox),
        Platform::Macos => Box::new(MacCheckbox),
    }
}

fn render(platform: Platform) -> String {
    let button = create_button(platform);
    // A later edit special-cased one product and the mix went unnoticed:
    let checkbox = create_checkbox(Platform::Macos);
    format!("{} | {}", button.press(), checkbox.switch())
}

fn main() {
    assert_eq!(
        render(Platform::Windows),
        "windows button pressed | mac checkbox switched"
    );
    println!("a mixed family compiles and ships");
}
```

Worse: nothing ties the two products to one family. Every call site threads the
`platform` tag again, so one changed line produces a Windows button in a Mac
dialog — legal, compiling, asserted-by-accident above. The associated-type trait
makes that state unnameable: the impl picks `B` and `C` once, and the client
only ever asks one factory. The tag functions also erase to `Box<dyn _>` on
every call even when the family is known at the call site — heap allocation and
a vtable lookup per product, the cost
[prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) assigns to genuinely open
sets. If the family truly arrives from runtime configuration, that cost is the
price of the `GuiFactoryDynamic` shape and worth paying; here it is paid per
widget for a value the code already had.

## Related

- [model-trait-outputs-as-associated-types](model-trait-outputs-as-associated-types.md) — the mechanism this rides on:
  products are outputs chosen once by the implementor
- [prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) — decides the other half of
  the rule, when to erase the factory to `dyn`
- [factory-method-as-default-trait-method](factory-method-as-default-trait-method.md) — the sibling: one product chosen
  by a hook, not a whole family pinned by associated types
- [simple-factory-function-returns-enum-or-dyn](simple-factory-function-returns-enum-or-dyn.md) — creation where a value, not
  a type parameter, picks a single product
- [keep-public-traits-object-safe](keep-public-traits-object-safe.md) — only the `dyn` factory variant needs
  this; the associated-type trait may use generics freely

## Sources

Upstream: <https://github.com/RefactoringGuru/design-patterns-rust> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- design-patterns-rust — creational/abstract-factory/README.md: the pattern
  statement ("creating entire product families without specifying their concrete
  classes"), the `gui`/`windows-gui`/`macos-gui` library split with client code
  that "doesn't depend on specific types of GUI elements", the `GuiFactory`
  trait (`type B: Button; type C: Checkbox`) implemented "via generics which
  allow the compiler to create a code that does NOT require dynamic dispatch in
  runtime", and `GuiFactoryDynamic` returning
  `Box<dyn Button>`/`Box<dyn Checkbox>` "if a concrete type of abstract factory
  is not known at the compilation time".
- Design-Patterns-and-Best-Practices-in-Rust —
  ch5/correct-calculator/src/factory.rs: `TokenFactory` with
  `type Number: NumberToken; type Operator: OperatorToken` and fallible
  `create_number`/`create_operator`; `StandardFactory` versus
  `ScientificFactory`, whose family changes number formatting *and* replaces the
  operator type with one that carries functions — the co-varying product line
  that one impl pins together.
