<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/keep-public-traits-object-safe.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Keep public traits object-safe; quarantine generic methods behind `where Self: Sized`

> TL;DR: Decide early whether the trait must work as `dyn Trait`; keep the core
> methods object-safe (dyn-compatible: callable through `dyn`, which dispatches
> through a runtime vtable of method pointers) and push generic or
> `Self`-dependent methods behind `where Self: Sized` so they leave the vtable
> instead of poisoning the trait.

## Use when / avoid when

Keep the trait object-safe when:

- You publish a trait callers may hold as `&dyn Trait` or `Box<dyn Trait>` —
  heterogeneous collections, pluggable handlers — because one generic method
  without `where Self: Sized` removes `dyn` usability from the whole trait, not
  just from that method's users.
- You add convenience methods with their own type parameters to a trait already
  used as an object: `Iterator` marks its generic adaptors `where Self: Sized`
  for exactly this reason, and `io::Read` / `io::Write` are shaped to be used as
  objects.

Skip the quarantine when:

- The trait is a pure static-dispatch bound and no `dyn` use is intended —
  api-guidelines says decide early; don't bend the design for object safety you
  will never exercise.
- A non-object-safe method is the trait's core purpose and callers need it
  through a pointer: `where Self: Sized` only hides the method on `dyn` values.
  Redesign instead — an enum, or split the trait so the object-safe part stands
  alone.

## Idiomatic

```rust
trait Formatter {
    fn format(&self, item: &str) -> String;

    // Generic helper: excluded from the vtable, so `dyn Formatter` stays legal.
    fn format_all<I>(&self, items: I) -> Vec<String>
    where
        I: IntoIterator<Item = String>,
        Self: Sized,
    {
        items.into_iter().map(|s| self.format(&s)).collect()
    }
}

struct Upper;

impl Formatter for Upper {
    fn format(&self, item: &str) -> String {
        item.to_uppercase()
    }
}

struct Quoter;

impl Formatter for Quoter {
    fn format(&self, item: &str) -> String {
        format!("\"{item}\"")
    }
}

// Compile-time canary: this line stops building the day the trait loses
// object safety, long before a caller hits the real error.
const _: Option<&dyn Formatter> = None;

fn main() {
    let formats: Vec<Box<dyn Formatter>> = vec![Box::new(Upper), Box::new(Quoter)];
    let rendered: Vec<String> = formats.iter().map(|f| f.format("note")).collect();
    assert_eq!(rendered, ["NOTE", "\"note\""]);
    assert_eq!(
        Upper.format_all(["a".to_string(), "b".to_string()]),
        ["A", "B"]
    );
    println!("{rendered:?}");
}
```

## Non-idiomatic

```rust,ignore
// fails: the trait `Formatter` is not dyn compatible
trait Formatter {
    fn format(&self, item: &str) -> String;

    // One generic method without `where Self: Sized` makes the whole trait
    // unusable as an object.
    fn format_all<I: IntoIterator<Item = String>>(&self, items: I) -> Vec<String> {
        items.into_iter().map(|s| self.format(&s)).collect()
    }
}

struct Upper;

impl Formatter for Upper {
    fn format(&self, item: &str) -> String {
        item.to_uppercase()
    }
}

fn main() {
    let formats: Vec<Box<dyn Formatter>> = vec![Box::new(Upper)];
    println!("{}", formats.len());
}
```

Worse — the entire trait can no longer be made into an object (rustc's E0038
object-safety error). `format_all` carries its own generic parameter, so rustc
cannot build a vtable covering it, and the error fires at the
`Box<dyn Formatter>` line, far from the method that caused it. C-OBJECT lists
what trait objects fundamentally cannot do — generic methods, `Self` outside
receiver position — and what they cost: "dynamic dispatch and fat pointers" (a
`dyn` reference is data address plus vtable), indirection that forfeits
inlining. The fix is not deleting the convenience: `where Self: Sized` keeps it
callable on every concrete type and keeps `dyn Formatter` legal; the method
simply leaves the vtable, and the trait's object story stays intact.

## Related

- [use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md) — object safety is the entry ticket
  for the `Vec<Box<dyn Trait>>` fix that note prescribes
- [prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) — the decide-early other
  half: a trait chosen as a generic bound never needs this quarantine
- [bind-dyn-trait-in-binding-for-stack-dispatch](bind-dyn-trait-in-binding-for-stack-dispatch.md) — stack-dispatched
  `&mut dyn Trait` bindings demand an object-safe trait too
- [avoid-downcasting-trait-objects](avoid-downcasting-trait-objects.md) — downcasting to reach a quarantined
  method through `dyn` is the wrong escape; split the trait instead

## Sources

Upstream: <https://github.com/rust-lang/api-guidelines>

- api-guidelines — src/flexibility.md: C-OBJECT, "Traits are object-safe if they
  may be useful as a trait object"; the generic-method trait that is not
  object-safe, fixed by adding `where Self: Sized` to exclude the method from
  the trait object; std examples — `Iterator`'s generic methods marked
  `where Self: Sized`, `io::Read`/`io::Write` used as objects; trait-object
  advantages (heterogeneity, code size) and disadvantages (no generic methods,
  no `Self` beyond the receiver, dynamic dispatch and fat pointers)
