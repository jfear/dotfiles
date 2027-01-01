<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/factory-method-as-default-trait-method.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Render Factory Method as a required creation hook under a default algorithm

> TL;DR: the flow that consumes the product is a default trait method written
> once; product creation is the one required method every impl overrides —
> returning `Box<dyn Product>` for an open set, an associated product type for a
> compile-time-known one.

## Use when / avoid when

Use the trait-hook rendering when:

- You are porting a GoF factory-method sketch: design-patterns-rust renders the
  pattern as "an interface for creating objects in a supertrait, but allows
  subtraits to alter the type of objects that will be created" — in Rust,
  "subtraits" become impls that override one method.
- There is a shared flow around the product: `Dialog::render` in
  design-patterns-rust is a default method that only calls `create_button`, so
  concrete dialogs supply the button and inherit the flow — "most of the app
  code doesn't depend on specific types of GUI elements".
- The product type is chosen by which impl you have, and the right impl may
  itself be selected at runtime — the chapter's app can use several GUI
  implementations "depending on the current environment or configuration".
- The set of products is closed and call sites know it: swap `Box<dyn Button>`
  for an associated product type — the same README's maze game reproduces the
  GoF example "using generics (*static dispatch*)".

Avoid when:

- The choice of product is data at the call site, not a property of the
  implementor — a plain factory function is the honest shape
  ([simple-factory-function-returns-enum-or-dyn](simple-factory-function-returns-enum-or-dyn.md)).
- The hook would create the only object, with no flow using it: an inherent
  constructor or `From` impl; a pattern around one call is ceremony.
- The factory must supply a whole family of co-varying products: the README
  itself points to the Abstract Factory example, which "demonstrates even
  greater separation of Factory interface and its implementations"
  ([abstract-factory-via-associated-types](abstract-factory-via-associated-types.md)).

## Idiomatic

The source keeps the product types in sibling modules (`html_gui`,
`windows_gui`); modules carry none of the idiom, so the block is one file.

```rust
trait Button {
    fn render(&self) -> String;
    fn on_click(&self) -> String;
}

/// Dialog has a factory method `create_button`.
trait Dialog {
    /// The factory method. It must be overridden with a concrete impl.
    fn create_button(&self) -> Box<dyn Button>;

    // The shared flow: written once, calls only the hook.
    fn render(&self) -> String {
        let button = self.create_button();
        format!("{} then {}", button.render(), button.on_click())
    }

    fn refresh(&self) -> String {
        "Dialog - Refresh".to_string()
    }
}

struct HtmlButton;

impl Button for HtmlButton {
    fn render(&self) -> String {
        "<button>Test Button</button>".to_string()
    }

    fn on_click(&self) -> String {
        "Click! Button says - 'Hello World!'".to_string()
    }
}

struct HtmlDialog;

impl Dialog for HtmlDialog {
    fn create_button(&self) -> Box<dyn Button> {
        Box::new(HtmlButton)
    }
}

struct WindowsButton;

impl Button for WindowsButton {
    fn render(&self) -> String {
        "Drawing a Windows button".to_string()
    }

    fn on_click(&self) -> String {
        "Click! Hello, Windows!".to_string()
    }
}

struct WindowsDialog;

impl Dialog for WindowsDialog {
    fn create_button(&self) -> Box<dyn Button> {
        Box::new(WindowsButton)
    }
}

// Client code works with every dialog through the abstract trait alone.
fn ui(dialog: &dyn Dialog) -> Vec<String> {
    vec![dialog.render(), dialog.refresh()]
}

fn main() {
    assert_eq!(
        ui(&HtmlDialog),
        [
            "<button>Test Button</button> then Click! Button says - 'Hello World!'",
            "Dialog - Refresh",
        ]
    );
    assert_eq!(
        ui(&WindowsDialog)[0],
        "Drawing a Windows button then Click! Hello, Windows!"
    );
    println!("two dialogs, one flow, zero concrete types in the client");
}
```

Each concrete dialog contains exactly one method — the hook — and still gets the
whole `render`/`refresh` flow, because the flow calls `self.create_button` and
dispatch lands on the impl's product. `Box<dyn Button>` is what keeps the dialog
set open to later impls; when the products are all known, the associated-type
spelling (`type Product: Button` in the hook's place, as in the maze-game
variant) trades the box for static dispatch
([prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md)).

## Non-idiomatic

```rust
// Same traits, but the flow is re-typed per dialog and the product is
// hardcoded inside it.
trait Button {
    fn render(&self) -> String;
    fn on_click(&self) -> String;
}

struct HtmlButton;

impl Button for HtmlButton {
    fn render(&self) -> String {
        "<button>Test Button</button>".to_string()
    }

    fn on_click(&self) -> String {
        "Click! Button says - 'Hello World!'".to_string()
    }
}

struct WindowsButton;

impl Button for WindowsButton {
    fn render(&self) -> String {
        "Drawing a Windows button".to_string()
    }

    fn on_click(&self) -> String {
        "Click! Hello, Windows!".to_string()
    }
}

trait Dialog {
    fn render(&self) -> String;
    fn refresh(&self) -> String;
}

struct HtmlDialog;

impl Dialog for HtmlDialog {
    fn render(&self) -> String {
        let button = HtmlButton;
        format!("{} then {}", button.render(), button.on_click())
    }

    fn refresh(&self) -> String {
        "Dialog - Refresh".to_string()
    }
}

struct WindowsDialog;

impl Dialog for WindowsDialog {
    fn render(&self) -> String {
        let button = WindowsButton;
        format!("{} then {}", button.render(), button.on_click())
    }

    fn refresh(&self) -> String {
        "Dialog - Refresh".to_string()
    }
}

fn main() {
    assert_eq!(
        HtmlDialog.render(),
        "<button>Test Button</button> then Click! Button says - 'Hello World!'"
    );
    assert_eq!(
        WindowsDialog.render(),
        "Drawing a Windows button then Click! Hello, Windows!"
    );
    println!("the flow now exists once per dialog");
}
```

Worse: the only thing that varies between the dialogs is which button is
constructed, yet each impl re-states the composition flow *and* the `refresh`
text. A change to the flow — logging around `render`, a title line, a new step —
is an edit to every impl, and two impls drifting apart still compiles (there is
no default to diverge *from*). Worse also for reuse: the creation decision is
welded inside `render`, so a caller that wants an HTML button without the dialog
must go construct `HtmlButton` itself — the concrete type is back in client
code, exactly what the pattern exists to remove. What is missing relative to the
idiomatic block is one line of shape: make creation the required method and the
flow a default that calls it.

## Related

- [render-template-method-as-default-trait-method](render-template-method-as-default-trait-method.md) — the flow half *is*
  template method; factory method is that skeleton applied to construction
- [abstract-factory-via-associated-types](abstract-factory-via-associated-types.md) — when the hook must return a whole
  family, not one product
- [simple-factory-function-returns-enum-or-dyn](simple-factory-function-returns-enum-or-dyn.md) — the same creation when the
  discriminator is runtime data instead of the implementor's identity
- [prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) — `Box<dyn Product>` vs the
  associated-type hook
- [keep-public-traits-object-safe](keep-public-traits-object-safe.md) — `&dyn Dialog` works only while the trait
  stays object-safe

## Sources

Upstream: <https://github.com/RefactoringGuru/design-patterns-rust>

- design-patterns-rust — creational/factory-method/README.md: the definition
  ("an interface for creating objects in a supertrait, but allows subtraits to
  alter the type of objects that will be created"), the render-dialog example
  whose client code "doesn't depend on specific types of GUI elements" and
  selects the dialog from environment or configuration, the maze-game variant
  implemented "using generics (*static dispatch*)", and the pointer that the
  Abstract Factory example "demonstrates even greater separation of Factory
  interface and its implementations".
- design-patterns-rust — creational/factory-method/render-dialog/gui.rs: the
  `Dialog` trait — required `create_button(&self) -> Box<dyn Button>` carrying
  the doc comment "The factory method. It must be overridden with a concrete
  implementation", with default `render` calling the hook and default `refresh`
  completing the shared flow the concrete dialogs never restate.
