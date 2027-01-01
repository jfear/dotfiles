<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/avoid-downcasting-trait-objects.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Add the behavior to the trait instead of downcasting `&dyn Any` to concrete types

> TL;DR: when a trait-object call site needs a concrete type's method, extend
> the trait so `dyn` can see it; reserve `as_any`/`downcast_ref` (runtime type
> tests) for traits you cannot change.

## Use when / avoid when

Avoid downcasting when:

- You are about to add `fn as_any(&self) -> &dyn Any` to your own trait "just in
  case" — that makes runtime type-testing part of your API, and every consumer
  grows the same `if let` ladder.
- One call site needs a method the implementors obviously share (damage, area,
  serialize): the trait is under-specified; adding the method makes the compiler
  enforce it on every implementor.
- The implementor set is closed and you own it — a restructure to an enum with
  an exhaustive `match` turns "new case not handled" into a compile error
  ([match-exhaustively-on-internal-enums](match-exhaustively-on-internal-enums.md)), which a downcast ladder never
  does.

Downcast only as a last resort when:

- The trait is foreign or frozen — a trait object from another crate, or a
  published API whose breaking change costs more than a local type test.
- The special case truly belongs to one concrete type rather than to every
  implementor (diagnostics for a known error struct, say) — then keep the test
  narrow and handle the "nothing matched" case on purpose.

## Idiomatic

```rust
// The behavior the call site needs lives on the trait, so `dyn` sees it.
trait Effect {
    fn name(&self) -> String;
    fn damage(&self) -> usize;
}

struct Spark;
struct Echo;
struct Frost;

impl Effect for Spark {
    fn name(&self) -> String {
        "spark".to_string()
    }
    fn damage(&self) -> usize {
        1
    }
}

impl Effect for Echo {
    fn name(&self) -> String {
        "echo".to_string()
    }
    fn damage(&self) -> usize {
        2
    }
}

// A new implementor cannot be forgotten: the compiler demands `damage`.
impl Effect for Frost {
    fn name(&self) -> String {
        "frost".to_string()
    }
    fn damage(&self) -> usize {
        4
    }
}

fn total_damage(effects: &[Box<dyn Effect>]) -> usize {
    effects.iter().map(|e| e.damage()).sum()
}

fn main() {
    let effects: Vec<Box<dyn Effect>> =
        vec![Box::new(Spark), Box::new(Echo), Box::new(Frost)];
    assert_eq!(total_damage(&effects), 7);
    let names: Vec<String> = effects.iter().map(|e| e.name()).collect();
    println!("{names:?} deal {} damage", total_damage(&effects));
}
```

## Non-idiomatic

```rust
use std::any::Any;

// The published trait lacks `damage`, so `as_any` was added "just in case" —
// the exact shape idiomatic-rust-book ch02 codes as the answer.
trait Effect {
    fn name(&self) -> String;
    fn as_any(&self) -> &dyn Any;
}

struct Spark;
struct Echo;
struct Frost;

impl Spark {
    fn damage(&self) -> usize {
        1
    }
}

impl Echo {
    fn damage(&self) -> usize {
        2
    }
}

impl Frost {
    fn damage(&self) -> usize {
        4
    }
}

impl Effect for Spark {
    fn name(&self) -> String {
        "spark".to_string()
    }
    fn as_any(&self) -> &dyn Any {
        self
    }
}

impl Effect for Echo {
    fn name(&self) -> String {
        "echo".to_string()
    }
    fn as_any(&self) -> &dyn Any {
        self
    }
}

impl Effect for Frost {
    fn name(&self) -> String {
        "frost".to_string()
    }
    fn as_any(&self) -> &dyn Any {
        self
    }
}

fn total_damage(effects: &[Box<dyn Effect>]) -> usize {
    effects
        .iter()
        .map(|e| {
            if let Some(s) = e.as_any().downcast_ref::<Spark>() {
                s.damage()
            } else if let Some(e) = e.as_any().downcast_ref::<Echo>() {
                e.damage()
            } else {
                0 // Frost joined later: compiles, matches nothing, deals 0
            }
        })
        .sum()
}

fn main() {
    let effects: Vec<Box<dyn Effect>> =
        vec![Box::new(Spark), Box::new(Echo), Box::new(Frost)];
    // The silent skip is invisible: no compile error, no runtime signal.
    assert_eq!(total_damage(&effects), 3);
    println!("3 damage — Frost's 4 vanished with no warning");
}
```

Worse: dispatch written by hand, and silently incomplete. The ladder re-creates
what a vtable (the runtime dispatch table) already does — pick the arm for the
runtime type — but does it outside the type system: adding `Frost` compiles, and
every ladder that forgot it contributes the `else` branch's `0` at runtime, no
error, no warning. The same argument applies one notch earlier: `as_any` on the
trait advertises "downcast me" to every downstream crate forever, so a trait you
extend by adding a method stays extensible, while a trait you extend by adding
type tests freezes its consumer code into guess-which-type chains.

The other camp, fairly stated: idiomatic-rust-book ch02 codes `as_any` +
`downcast_ref` as *the* answer for reaching inherent methods (defined on the
struct, not on the trait) through a `Vec<Box<dyn MyTrait>>`, and the technique
has real merits — it is completely safe (`downcast_ref` returns `Option`, no
`unsafe`), and when the trait is foreign or frozen it is the only tool
available. Read the book's own example closely, though: its `trait_hello` impls
already delegate to each struct's inherent `struct_hello`, so the trait carried
the behavior before a single downcast ran; the ladder only re-derives what trait
dispatch had printed one line earlier. Extend the trait first; reach for `Any`
when the trait is truly not yours to change.

## Related

- [use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md) — `dyn` is right for the mixed set;
  a downcast ladder is the smell that the trait is too thin for it
- [prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) — check the set is really
  open before erasing at all; a closed set that keeps getting downcast wants
  generics or an enum
- [match-exhaustively-on-internal-enums](match-exhaustively-on-internal-enums.md) — the restructure that replaces the
  ladder: a new variant fails loudly where a chain skips silently
- [seal-traits-for-controlled-extension](seal-traits-for-controlled-extension.md) — same author-side question, opposite
  lever: decide who may add implementations, once, in the trait definition

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book>

- idiomatic-rust-book — ch02/trait-objects/src/main.rs (counter-position):
  `MyTrait::as_any` returning `&dyn Any` plus `downcast_ref::<MyStruct1>()`
  chains reach inherent `struct_hello` methods through `Vec<Box<dyn MyTrait>>`;
  the same chapter's `trait_hello` impls delegate to those methods, showing the
  trait carrying the behavior all along
