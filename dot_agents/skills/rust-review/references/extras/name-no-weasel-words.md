# Name types for the job they do, and let `as_`/`to_`/`into_` state the cost

> TL;DR: `Manager`, `Service`, `Util`, `Helper`, `Data` are shrugs in a
> type position — nearly everything manages or serves something; name the
> job. Acronyms are words (`HttpServer`, not `HTTPServer`), and prefixes
> are a cost contract: `as_` borrows free, `to_` allocates, `into_` consumes.

## Use when / avoid when

Use when:

- Naming a new type: state the behavior — `Scheduler`, `Validator`,
  `Registry`, or the plain plural noun. Step-by-step assembly is a
  `Builder`; "make me one" is a closure, not a `ConnectionFactory`
  ([prefer-free-functions-over-doer-objects](../idioms/prefer-free-functions-over-doer-objects.md)).
- Casing identifiers: one case per acronym so boundaries stay parseable;
  std is consistent (`TcpStream`, `Uri`, `Uuid`).
- Naming conversions: `as_pending(&self) -> &[T]` is free,
  `to_report(&self) -> String` allocates, `into_pending(self)` consumes.

Avoid when:

- Variables: `booking_service` as a variable is fine — the empty word is
  the problem in type and trait names, where it is a design statement.
- Inventing a fourth prefix: a cost that fits none of the three needs a
  verb (`render`, `encode`), not a new convention.

## Idiomatic

```rust
/// Sends confirmed bookings to the carrier — the name says the job.
pub struct BookingDispatcher {
    pending: Vec<String>,
}
impl BookingDispatcher {
    /// Free borrow: `as_` promises O(1) and no allocation.
    pub fn as_pending(&self) -> &[String] {
        &self.pending
    }

    /// Allocates: `to_` warns that a fresh value is computed.
    pub fn to_report(&self) -> String {
        format!("{} pending", self.pending.len())
    }

    /// Consumes: `into_` hands the buffer over with the receiver.
    pub fn into_pending(self) -> Vec<String> {
        self.pending
    }
}

fn main() {
    let dispatcher = BookingDispatcher {
        pending: vec!["B-7".to_owned()],
    };
    assert_eq!(dispatcher.to_report(), "1 pending");
    assert_eq!(dispatcher.into_pending(), ["B-7"]);
}
```

## Non-idiomatic

```rust
/// What does it do with bookings — store, validate, send? "Manager"
/// declines to answer, and the type grows to do all three.
pub struct BookingManager {
    data: Vec<String>,
}

impl BookingManager {
    /// Lies about cost: an `as_` that allocates trains callers to
    /// distrust every prefix.
    pub fn as_report(&self) -> String {
        format!("{} pending", self.data.len())
    }
}
/// ALL-CAPS acronyms blur the boundary: `HTTPS` + `erver`?
pub struct HTTPServer;
```

Empty names are load-bearing for the wrong reason: a `BookingManager`
accumulates whatever the next feature needs because its name excludes no
responsibility — the weasel word seeds the god object — and a lying
prefix spends the channel that tells callers the cost.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rules `name-weasel-words`, `name-acronym-word`, `name-as-free`, `name-into-ownership`, `name-to-expensive` — https://github.com/leonardomso/rust-skills
- Rust API Guidelines, naming — https://rust-lang.github.io/api-guidelines/naming.html
