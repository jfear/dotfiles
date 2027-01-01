<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/reserve-deref-for-smart-pointers.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Reserve `Deref` for smart pointers, never pseudo-inheritance or coercion

> TL;DR: `Deref` exists so `.` walks one layer of indirection to the pointed-to
> type; implementing it to inherit methods or to pass one type off as another
> compiles, but surprises every reader and breaks generic code — write facade
> (forwarding) methods or traits instead.

## Use when / avoid when

Avoid when:

- You want `Bar` to "inherit" `Foo`'s methods: embedding a `Foo` field and
  implementing `Deref<Target = Foo>` makes `bar.m()` resolve, but it is a misuse
  — Rust has no struct inheritance, and the method lookup is completely
  implicit.
- You implement `Deref` just so `Person` can answer `String` methods (or an
  operator struct can answer its stack's methods): the API guidelines' C-DEREF
  rule restricts `Deref`/`DerefMut` to smart pointers precisely because the
  compiler uses them implicitly in method resolution.

Use instead:

- Explicit facade methods (`fn name(&self) -> &str { self.animal.name() }`)
  where a few calls need forwarding.
- A trait implemented per type where you actually want shared behavior and
  generic dispatch (`&dyn Trait`), since traits implemented by the inner type
  are *not* automatically implemented by the wrapper.

## Idiomatic

```rust,run
struct Animal {
    name: String,
}

impl Animal {
    fn new(name: &str) -> Self {
        Self {
            name: name.to_string(),
        }
    }
    fn name(&self) -> &str {
        &self.name
    }
}

trait Speak {
    fn name(&self) -> &str;
    fn speak(&self) -> &str;
}

struct Dog {
    animal: Animal,
}

impl Dog {
    fn new(name: &str) -> Self {
        Self {
            animal: Animal::new(name),
        }
    }
}

impl Speak for Dog {
    fn name(&self) -> &str {
        self.animal.name()
    }
    fn speak(&self) -> &str {
        "Woof!"
    }
}

fn announce(speaker: &dyn Speak) -> String {
    format!("{} says {}", speaker.name(), speaker.speak())
}

fn main() {
    let dog = Dog::new("Rusty");
    assert_eq!(dog.name(), "Rusty");
    assert_eq!(announce(&dog), "Rusty says Woof!");
    println!("{}", announce(&dog));
}
```

Composition kept explicit: `Dog` owns an `Animal`, forwards `name()` with a
named method, and joins generic code through `Speak` — a bound the compiler can
check and a reader can see. The community patterns book names exactly these two
alternatives: reimplement using traits, or write out the facade methods to
dispatch manually.

## Non-idiomatic

```rust,run
use std::ops::Deref;

struct Animal {
    name: String,
}

impl Animal {
    fn new(name: &str) -> Self {
        Self {
            name: name.to_string(),
        }
    }
    fn name(&self) -> &str {
        &self.name
    }
}

struct Dog(Animal);

impl Dog {
    fn new(name: &str) -> Self {
        Self(Animal::new(name))
    }
    fn speak(&self) -> &str {
        "Woof!"
    }
}

impl Deref for Dog {
    type Target = Animal;
    fn deref(&self) -> &Animal {
        &self.0
    }
}

fn main() {
    let dog = Dog::new("Rusty");
    assert_eq!(dog.name(), "Rusty");
    println!("{} says {}", dog.name(), dog.speak());
}
```

Worse, though it compiles and runs: `dog.name()` works only because `.`
auto-dereferences `Dog` into its `Animal` field — dereferencing is supposed to
turn a pointer-to-`T` into a `T`, not convert between two unrelated types. The
consequences the sources spell out: the call site gives no hint where `name()`
came from; `Animal`'s traits are not implemented for `Dog`, so bounds checking
and generic code behave surprisingly; inside the inherited method `self` is the
`Animal`, not the `Dog`; and the emulation is single-inheritance only, so
Java-trained readers will expect more than it delivers. The same book chapters
show the trick scaled up — `Person(String, String, u32)` deref-ing to `String`
so `ferris.len()` silently reads the first name, and a calculator operator
deref-ing to its operand stack to borrow `push_operand`/`pop_operand` — all
three save one forwarding line and cost a reader.

## Related

- [implement-deref-to-expose-borrowed-view](implement-deref-to-expose-borrowed-view.md) — the legitimate use of the same
  trait: an owning collection handing out a borrowed view of its own data
- [freeze-ownership-with-deref-only-newtype](freeze-ownership-with-deref-only-newtype.md) — `Deref` kept honest: a wrapper
  that really is a smart pointer to the value it froze
- [use-newtype-to-distinguish-same-shaped-values](use-newtype-to-distinguish-same-shaped-values.md) — newtypes done right expose
  behavior through explicit methods, not invisible coercion

## Sources

Upstream: <https://github.com/rust-unofficial/patterns> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>
, <https://github.com/brndnmtthws/idiomatic-rust-book> ,
<https://github.com/rust-lang/api-guidelines>

- patterns — src/anti_patterns/deref.md: `Bar` derefs to an embedded `Foo` so
  `b.m()` resolves; disadvantages (surprise, no subtyping, traits not carried
  over, `self` semantics, single inheritance) and the trait/facade alternatives;
  the trait "is designed for the implementation of custom pointer types … not
  convert between different types"
- Design-Patterns-and-Best-Practices-in-Rust — ch2/bad_calculator/src/main.rs:
  `AdditionOperator` implements `Deref` and `DerefMut` with
  `Target = OperandStack` purely so stack methods resolve through the operator
  type
- idiomatic-rust-book — ch10/misusing-deref/src/main.rs:
  `Person(String, String, u32)` with `Deref<Target = String>`, so `ferris.len()`
  answers for a person
- idiomatic-rust-book — ch10/polymorphism-emulation-deref/src/main.rs: `Dog` and
  `Cat` newtypes deref to `Animal` to emulate inheritance of `name()`, the shape
  reproduced in the Non-idiomatic block above
- api-guidelines — src/predictability.md: C-DEREF, "Only smart pointers
  implement `Deref` and `DerefMut`" — the traits are used implicitly by the
  compiler and the method-resolution rules exist specifically for smart pointers
