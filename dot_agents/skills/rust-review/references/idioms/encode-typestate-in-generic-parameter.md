<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/encode-typestate-in-generic-parameter.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Encode protocol state in a `PhantomData` type parameter so invalid calls do not compile

> TL;DR: give the struct a state type parameter held by `PhantomData` (a marker
> field that stores no data), put each state's methods in that state's `impl`
> block, and have transitions consume `self` and return the next state's type —
> out-of-protocol calls then name a method the type does not have.

## Use when / avoid when

Use when:

- A type's methods guard their bodies on a state field ("already connected",
  "send on closed connection") — those guards sketch a protocol the type system
  can hold instead.
- Some operations should only *exist* in some states: the samsa consumer gets
  `receive` only while `Subscribed`; the book's session gets `update_property`
  only while `Authenticated`.
- The code path already knows the state statically — the patterns book's storage
  server "will know whether a request is an NFS request or a BOOTP request", yet
  a runtime enum forces every caller to handle the other protocol's `None`.

Avoid when:

- The split comes from construction or partial initialization — the patterns
  book's alternative is the builder ([use-builder-for-complex-construction](use-builder-for-complex-construction.md)).
- Only behavior differs while the API stays the same — the patterns book's other
  alternative is the Strategy pattern ([render-strategy-as-trait-or-closure](render-strategy-as-trait-or-closure.md)).
- The state is a runtime input that must move or live in one collection:
  instantiating a type parameter per state makes the states different types,
  which `dyn` or an enum does not ([use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md)).
- Code size matters at a crate boundary: each instantiation compiles its own
  copy — the patterns book flags the binary growth monomorphization brings
  ([avoid-monomorphization-at-crate-boundaries](avoid-monomorphization-at-crate-boundaries.md)).

## Idiomatic

```rust
use std::marker::PhantomData;

// The marker trait keeps the parameter honest: only declared states can
// fill it. Seal it if the state set must stay closed to downstream crates.
trait State {}

struct Connection<S: State> {
    bytes_sent: usize,
    marker: PhantomData<S>,
}

struct Closed;
struct Open;
impl State for Closed {}
impl State for Open {}

impl Connection<Closed> {
    fn new() -> Self {
        Self {
            bytes_sent: 0,
            marker: PhantomData,
        }
    }
    fn open(self) -> Connection<Open> {
        Connection {
            bytes_sent: self.bytes_sent,
            marker: PhantomData,
        }
    }
}

impl Connection<Open> {
    fn send(&mut self, msg: &str) {
        self.bytes_sent += msg.len();
    }
    fn close(self) -> Connection<Closed> {
        Connection {
            bytes_sent: self.bytes_sent,
            marker: PhantomData,
        }
    }
}

fn main() {
    let mut conn = Connection::new().open();
    conn.send("hello");
    let conn = conn.close();
    assert_eq!(conn.bytes_sent, 5);
}
```

`PhantomData<S>` marks a type parameter no field uses as still part of the type;
the marker trait bound stops callers inventing `Connection<u8>` states.
Transitions consume `self`, so the old state cannot be used after moving — the
bulb's and session's `turn_on`/`logout` shape.

## Non-idiomatic

```rust
#[derive(PartialEq)]
enum State {
    Closed,
    Open,
}

struct Connection {
    state: State,
    bytes_sent: usize,
}

impl Connection {
    fn new() -> Self {
        Self {
            state: State::Closed,
            bytes_sent: 0,
        }
    }
    fn open(&mut self) -> Result<(), &'static str> {
        if self.state == State::Open {
            return Err("already open");
        }
        self.state = State::Open;
        Ok(())
    }
    fn send(&mut self, msg: &str) -> Result<(), &'static str> {
        if self.state != State::Open {
            return Err("send on closed connection");
        }
        self.bytes_sent += msg.len();
        Ok(())
    }
    fn close(&mut self) -> Result<(), &'static str> {
        if self.state == State::Closed {
            return Err("already closed");
        }
        self.state = State::Closed;
        Ok(())
    }
}

fn main() {
    let mut conn = Connection::new();
    // The illegal call compiles and runs; only the guard stops it, at
    // runtime, for whoever remembers to check the Result.
    assert!(conn.send("hello").is_err());
    conn.open().unwrap();
    conn.send("hello").unwrap();
    conn.close().unwrap();
    assert_eq!(conn.bytes_sent, 5);
}
```

Worse: every operation returns `Result` even where the protocol says it cannot
fail, so in-protocol call sites still pay a `?` or `unwrap`, and "already open"
— a caller bug, not a recoverable condition — masquerades as a runtime error.
The guards themselves are voluntary: add a method tomorrow and forget the check,
and the impossible sequence is simply accepted. Adding a state is a grep over
every guard, with no exhaustiveness help because the checks are `if`s, not
`match`es. The patterns book's verdict on the runtime-enum shape: "every caller
of `mount_point()` must check for `None` and write code to handle it", even code
paths that provably never see the other state — it would be "far more optimal to
cause a compile-time error if the different request types were confused".

The same mistake against the typestate API — protocol state carried in the type
parameter, so each state exposes only its own methods — never reaches runtime;
there is no `send` on `Connection<Closed>` to call:

```rust,ignore
// fails: no method named `send` found for struct `Connection<Closed>` in the current scope
use std::marker::PhantomData;

trait State {}

struct Connection<S: State> {
    bytes_sent: usize,
    marker: PhantomData<S>,
}

struct Closed;
struct Open;
impl State for Closed {}
impl State for Open {}

impl Connection<Closed> {
    fn new() -> Self {
        Self {
            bytes_sent: 0,
            marker: PhantomData,
        }
    }
    fn open(self) -> Connection<Open> {
        Connection {
            bytes_sent: self.bytes_sent,
            marker: PhantomData,
        }
    }
}

impl Connection<Open> {
    fn send(&mut self, msg: &str) {
        self.bytes_sent += msg.len();
    }
    fn close(self) -> Connection<Closed> {
        Connection {
            bytes_sent: self.bytes_sent,
            marker: PhantomData,
        }
    }
}

fn main() {
    let mut conn = Connection::new();
    conn.send("hello");
}
```

## Related

- [express-preconditions-in-signature](express-preconditions-in-signature.md) — the general rule this is one
  technique for: put what the callee needs into types the caller proves once
- [use-builder-for-complex-construction](use-builder-for-complex-construction.md) — the patterns book's alternative
  when the split comes from partial initialization, not a protocol
- [prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) — typestate is static
  dispatch on the state parameter; that note covers when to erase instead
- [avoid-monomorphization-at-crate-boundaries](avoid-monomorphization-at-crate-boundaries.md) — the cost the patterns book
  admits: per-state instantiation duplicates code
- [seal-traits-for-controlled-extension](seal-traits-for-controlled-extension.md) — how to keep the state marker
  unimplementable so outsiders cannot add states
- [use-newtype-to-distinguish-same-shaped-values](use-newtype-to-distinguish-same-shaped-values.md) — the same instinct at value
  scale: make impossible combinations unrepresentable in the type

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>
, <https://github.com/rust-unofficial/patterns>

- idiomatic-rust-book — ch07/struct-tagging/src/main.rs:
  `LightBulb<State: BulbState>` holding `PhantomData<State>`, `On`/`Off` marker
  structs, `impl LightBulb<Off>` with `turn_on(self) -> LightBulb<On>` and the
  mirror `impl LightBulb<On>` — each state exposes only its own calls
- idiomatic-rust-book — ch08/session-state-machine/src/lib.rs:
  `Session<State: SessionState = Initial>` over `Initial`, `Anonymous`,
  `Authenticated`, `LoggedOut` markers; `update_property`/`logout` exist only on
  `Session<Authenticated>`, so an anonymous session cannot touch properties
- Design-Patterns-and-Best-Practices-in-Rust —
  ch10/samsa/src/typestate_consumer.rs: `Consumer<State>` with
  `Disconnected`/`Connected`/`Subscribed`/`Paused` marker states in a `states`
  module and per-state `impl` blocks; its unit test
  `invalid_transitions_prevented_at_compile_time` documents `receive`, `pause`,
  `resume` as absent on the wrong states
- patterns — src/functional/generics-type-classes.md: "turn many kinds of
  programming problems into 'static typing' problems";
  `FileDownloadRequest<P: ProtoKind>` splits the API so `mount_point` exists
  only on `FileDownloadRequest<Nfs>`, and the wrong-protocol `main` "would get a
  syntax error"; advantages (shared fields written once, `impl` blocks organized
  by state), disadvantage (binary size from monomorphization), alternatives
  (Builder for construction-driven splits, Strategy when only behavior differs)
