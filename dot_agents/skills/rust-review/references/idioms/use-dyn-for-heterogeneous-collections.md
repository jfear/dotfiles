<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/use-dyn-for-heterogeneous-collections.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Use `dyn` or an enum for heterogeneous collections; generics are not subclasses

> TL;DR: `Pet<Dog>` and `Pet<Cat>` are two unrelated types, so a generic
> parameter can never be the "base class" of a mixed collection — erase with
> `Vec<Box<dyn Animal>>` when the set is open, or enumerate it as an enum when
> you own every variant.

## Use when / avoid when

Avoid the generic-as-base-class shape when:

- You write `Vec<Pet<_>>` hoping `_` covers both `Pet<Dog>` and `Pet<Cat>` —
  inference fixes `_` to one concrete type and the other element is a type
  error.
- You are transliterating an OO base class: the type parameter stands for "any
  Animal" in your head, but to the compiler it stands for exactly *one* type per
  instantiation.
- Boxing or `Rc` is added next to make `Pet<Dog>` and `Pet<Cat>` "the same type"
  — pointer wrapping changes placement, not type identity.

Use instead:

- `Vec<Box<dyn Animal>>` when the set is open — anyone can implement the trait,
  elements are chosen at runtime.
- An enum (`enum Pet { Dog(Dog), Cat(Cat) }`) when you own every variant: no
  heap, no vtable (the runtime dispatch table), and `match` stays exhaustive.
- One generic call per site — `fn describe<A: Animal>(a: A)` — when the values
  never need to live in the same collection
  ([prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md)).

## Idiomatic

```rust,run
trait Animal {
    fn make_sound(&self) -> String;
}

struct Dog;
struct Cat;

impl Animal for Dog {
    fn make_sound(&self) -> String {
        "Woof!".to_string()
    }
}

impl Animal for Cat {
    fn make_sound(&self) -> String {
        "Meow!".to_string()
    }
}

// The book's `Pet<T: Animal>` with `T` erased: one type, many animals.
struct Pet {
    name: String,
    animal: Box<dyn Animal>,
}

impl Pet {
    fn new(name: String, animal: Box<dyn Animal>) -> Self {
        Pet { name, animal }
    }

    fn speak(&self) -> String {
        format!("{} says: {}", self.name, self.animal.make_sound())
    }
}

fn main() {
    let pets = vec![
        Pet::new("Buddy".to_string(), Box::new(Dog)),
        Pet::new("Whiskers".to_string(), Box::new(Cat)),
    ];
    let sounds: Vec<String> = pets.iter().map(Pet::speak).collect();
    assert_eq!(sounds, ["Buddy says: Woof!", "Whiskers says: Meow!"]);
    println!("{}", sounds.join(" / "));
}
```

## Non-idiomatic

```rust,ignore
// fails: expected `Pet<Dog>`, found `Pet<Cat>`
trait Animal {
    fn make_sound(&self) -> String;
}

struct Dog;
impl Animal for Dog {
    fn make_sound(&self) -> String {
        "Woof!".to_string()
    }
}

struct Cat;
impl Animal for Cat {
    fn make_sound(&self) -> String {
        "Meow!".to_string()
    }
}

// Misusing generics to emulate a base class
struct Pet<T: Animal> {
    name: String,
    animal: T,
}

impl<T: Animal> Pet<T> {
    fn new(name: String, animal: T) -> Self {
        Pet { name, animal }
    }

    fn speak(&self) -> String {
        format!("{} says: {}", self.name, self.animal.make_sound())
    }
}

fn main() {
    let dog_pet = Pet::new("Buddy".to_string(), Dog);
    let cat_pet = Pet::new("Whiskers".to_string(), Cat);

    // Attempt to create a vector of different pets
    let pets: Vec<Pet<_>> = vec![dog_pet, cat_pet];
    println!("{}", pets.len());
}
```

Worse — this *cannot compile*, and no legal rewrite keeps the generic. The
book's ch2 files this under its "Designing for Object Orientation" anti-pattern:
traits are not inheritance, so `Pet<Dog>` and `Pet<Cat>` are distinct types that
share no supertype; `Vec` needs one `T`, and E0308 (rustc's mismatched-types
error) says so. api-guidelines names the same wall from the generic side
(C-GENERIC, "homogeneous types"): "if `T` is a type parameter, it stands for a
*single* actual type. [...] Sometimes heterogeneous collections are useful; see
trait objects." The fix is to stop encoding "the animal's species" in the
struct's type: erase it (`Box<dyn Animal>` above), or, if the set is closed and
owned, make the element type an enum and keep dispatch as `match`.

The other camp, fairly stated: erasure is not free, so don't reach for `dyn`
where nothing is actually heterogeneous. C-OBJECT's disadvantage list — "Dynamic
dispatch and fat pointers [...] indirection and vtable dispatch, which can carry
a performance penalty", no generic methods, no `Self` — applies to every boxed
pet (a `&dyn`/`Box<dyn>` value is a fat pointer: data address plus vtable), and
idiomatic-rust-book's ch02 shows the default when call sites do know their
types: a generic `describe_type<T: SelfDescribing>` compiled to direct calls. If
each pet is handled one at a time by statically-known code, keep `Pet<T>`; erase
only at the boundary where mixing actually happens, and prefer an enum when you
own the variant list ([match-exhaustively-on-internal-enums](match-exhaustively-on-internal-enums.md)).

## Related

- [generics-minimize-parameter-assumptions](generics-minimize-parameter-assumptions.md) — the api-guidelines side of the
  same dyn-vs-generics decision; its "homogeneous types" disadvantage *is* this
  note
- [avoid-monomorphization-at-crate-boundaries](avoid-monomorphization-at-crate-boundaries.md) — another reason the `dyn` fix
  helps: the erased core compiles once
- [prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) — the decision rule this
  note's hard case settles: open set means erase
- [share-behavior-via-traits-not-struct-hierarchies](share-behavior-via-traits-not-struct-hierarchies.md) — the same OO
  transliteration fixed on the trait side instead of the collection side
- [avoid-downcasting-trait-objects](avoid-downcasting-trait-objects.md) — what *not* to do after erasing:
  recovering the concrete type signals a missing trait method
- [simple-factory-function-returns-enum-or-dyn](simple-factory-function-returns-enum-or-dyn.md) — where mixed pets get
  constructed: a factory handing back enum or `Box<dyn Trait>`

## Sources

Upstream:
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>
, <https://github.com/rust-lang/api-guidelines> ,
<https://github.com/brndnmtthws/idiomatic-rust-book>

- Design-Patterns-and-Best-Practices-in-Rust — ch2/pets/src/main.rs: the book's
  own worked anti-pattern — `Pet<T: Animal>` then
  `let pets: Vec<Pet<_>> = vec![dog_pet, cat_pet];`, E0308 at the second
  element; ch2 frames it as "Designing for Object Orientation"
- api-guidelines — src/flexibility.md: C-GENERIC "homogeneous types"
  disadvantage (`T` stands for a single actual type; see trait objects) and
  C-OBJECT advantages/disadvantages (counter-position: heterogeneity "when you
  need it, you really need it", paid for with vtable indirection, no generic
  methods, no `Self`)
- idiomatic-rust-book — ch02/describe-type/src/main.rs (counter-position): when
  call sites know their types, generic `describe_type<T: SelfDescribing>`
  compiles to direct dispatch — erase only where mixing is real
