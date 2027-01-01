<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/typestate-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Typestate in Rust — the protocol moves into the type parameter: ZST markers plus consuming transitions make out-of-protocol calls a compile error

> TL;DR: encode a value's lifecycle stage as a zero-sized marker type carried by
> a `PhantomData` field (a type-only tag with no storage), give each stage only
> its own `impl` block, and make transitions consume `self` and return the next
> stage's type — a call out of protocol then names a method the type does not
> have, so the invalid state is not handled at runtime, it never exists.

## The problem in unidiomatic Rust

A type whose methods guard their bodies on a stage field —
`if !self.connected { return Err("send on closed connection") }`, `Option`
payloads that "should be set by now" — has sketched a protocol in runtime
checks. The guards have two systematic costs:

- An out-of-protocol call survives to runtime. The enum rendering of a state
  machine (see [state-in-rust](state-in-rust.md)) makes every method callable in every state and
  returns `Result` from the illegal ones; that is the best a *runtime* state can
  do.
- In-protocol code pays for the states it cannot be in: unwrapping the payload
  that the call sequence guarantees present, or threading `Option` through
  layers that only run after the stage that fills it.

The Community book names the exact precondition for doing better: when the code
path "will know whether a request is an NFS request or a BOOTP request", a
runtime enum still forces every caller to handle the other protocol's `None` —
and its framing of the fix is the point of typestate in general: Rust "can turn
many kinds of programming problems into 'static typing' problems".[^1]

## The Rust rendering

The rendering has three moving parts: marker types, a phantom parameter, and
transitions that move the value — the single token the protocol tracks. Williams
builds exactly this for a consumer lifecycle in ch10: zero-sized markers
`Disconnected`, `Connected`, `Subscribed`, `Paused` in a `states` module,
`Consumer<State>` holding `PhantomData<State>`, one `impl` block per state
holding only the calls that stage permits, and every transition taking `self` by
value and returning the next stage's `Consumer<...>`; the chapter's unit test is
a comment listing the methods that "would not compile" on the wrong state.[^2]
Ch11 lifts the same machine one level abstract: transitions become trait methods
on small type-class traits (`Activatable`, `Suspendable`) whose associated
`Output` type *is* the next state, so generic code can demand "this transition
exists" as a bound.[^3]

A three-stage sequencing run shows the same machinery in miniature:

```rust,warn
use std::marker::PhantomData;

// Zero-sized state markers: values at compile time, nothing at runtime.
struct Planned;
struct Sequencing;
struct Done;

struct Run<State> {
    sample: String,
    yield_bases: u64,
    _state: PhantomData<State>,
}

impl Run<Planned> {
    fn new(sample: &str) -> Self {
        Run { sample: sample.to_string(), yield_bases: 0, _state: PhantomData }
    }

    fn start(self) -> Run<Sequencing> {
        Run { sample: self.sample, yield_bases: 4_200_000_000, _state: PhantomData }
    }
}

impl Run<Sequencing> {
    fn finish(self) -> Run<Done> {
        Run { sample: self.sample, yield_bases: self.yield_bases, _state: PhantomData }
    }
}

impl Run<Done> {
    fn bases(&self) -> u64 {
        self.yield_bases
    }
}

// State-neutral methods live in one impl<State> block, written once.
impl<State> Run<State> {
    fn sample(&self) -> &str {
        &self.sample
    }
}

fn main() {
    let planned = Run::new("sample-7");
    let done = planned.start().finish();
    assert_eq!(done.bases(), 4_200_000_000);
    assert_eq!(done.sample(), "sample-7");
    assert_eq!(std::mem::size_of::<Done>(), 0);
    println!("the protocol is the type");
}
```

The shape, drawn:

```text
   type parameter   Planned ────start()────▶ Sequencing ────finish()────▶ Done
                    (new)        consumes self          consumes self

   methods that exist   sample()   bases()
   Run<Planned>            yes       no
   Run<Sequencing>         yes       no
   Run<Done>               yes       yes
```

And the compile error is the feature; the `bases` query on a planned run fails
by name, not by value:

```rust,ignore
use std::marker::PhantomData;

struct Planned;
struct Done;

struct Run<State> {
    sample: String,
    yield_bases: u64,
    _state: PhantomData<State>,
}

impl Run<Done> {
    fn bases(&self) -> u64 {
        self.yield_bases
    }
}

fn main() {
    let planned =
        Run { sample: "sample-7".to_string(), yield_bases: 0, _state: PhantomData::<Planned> };
    // fails: no method named `bases` found for struct `Run<Planned>` in the current scope
    println!("{}", planned.bases());
}
```

Why the rendering takes this shape: generic parameters monomorphize, so each
`Run<Planned>`, `Run<Sequencing>`, `Run<Done>` compiles as its own type with
exactly the methods of its stage — no dispatch table consults a stage at
runtime, and `PhantomData` marks the parameter as logically present while
contributing nothing to layout (the markers are ZSTs; the assert above pins
`size_of::<Done>() == 0`).[^4] The linearity is free too: taking `self` by value
moves the token into the transition, so the previous stage's value cannot be
used again — the borrow checker enforces the protocol's one-token rule without
any extra machinery. The idiomatic-rust-book's `LightBulb<State: BulbState>` and
`Session<State>` projects are the same three-part machinery; the book's session
gets `update_property` only while `Authenticated`, exactly as Williams' ch10
consumer gets `receive` only while `Subscribed`.[^5]

Ecosystem lens: blessed.rs lists no typestate crate (checked 2026-12-30),[^8]
and the hand-rolled marker pattern above is the practice. The machine libraries
sit elsewhere on the spectrum: `smlang` is a procedural macro that compiles a
transition DSL into a *runtime* machine — a generated `States` enum plus
`process_event(self, event) -> Result<States, Error>`, i.e. the enum + `match`
rendering of [state-in-rust](state-in-rust.md) with the boilerplate derived, not per-state
types.[^6] The typestate idea instead shows up at construction time in
`typed-builder`: a derive emitting a builder whose missing required field or
repeated setter is a compile error rather than a failed `build()`.[^7]

## When it earns its keep

- Methods already carry "already connected" / "cannot do that yet" guards: the
  guards are a protocol the type system can hold instead — the write-time rule's
  opening test [encode-typestate-in-generic-parameter](../../../rust-review/references/idioms/encode-typestate-in-generic-parameter.md)
- Some operations must *not exist* rather than fail: `receive` while
  `Subscribed`, `publish` while reviewed; a security-relevant "impossible"
  belongs in a type, not a branch.[^2]
- Single-path flows the compiler can see whole — handshakes, sessions, builders
  — where every caller knows the stage statically.[^1]
- The state set is closed and the cost of states-as-types (one monomorphic
  instantiation each) is acceptable.

## When the language ate it

Nothing eats typestate itself — it survives as the compile-time end of the state
spectrum — but the language decides *which* problems are typestate problems, and
these variants belong elsewhere:

- Construction ordering only: that is a builder, whose consuming setters do the
  same trick for "all fields set before `build`" ([builder-in-rust](builder-in-rust.md)); the
  Community book lists it as the alternative when the split comes from partial
  initialization.[^1]
- The stage is a runtime input: values in different stages must coexist in one
  variable or collection, and instantiating a type per stage forbids exactly
  that — an enum or `dyn` machine owns it instead ([state-in-rust](state-in-rust.md)).
- Only behavior differs while the API stays whole: that is Strategy
  ([render-strategy-as-trait-or-closure](../../../rust-review/references/idioms/render-strategy-as-trait-or-closure.md)), not a lifecycle.
- Code size matters at a crate boundary: every instantiation compiles its own
  copy ([avoid-monomorphization-at-crate-boundaries](../../../rust-review/references/idioms/avoid-monomorphization-at-crate-boundaries.md)).
- The struct must become a trait object: generics over state defeat
  dyn-compatibility (each state is its own concrete type, so no single `dyn`
  type spans the stages); the runtime machine is the dyn-compatible rendering.

## Related

- [encode-typestate-in-generic-parameter](../../../rust-review/references/idioms/encode-typestate-in-generic-parameter.md) — the write-time rule: markers,
  `PhantomData`, consume-`self` transitions
- [state-in-rust](state-in-rust.md) — the same machines one level down: enum + `match` and
  `dyn State` when the stage is runtime data
- [builder-in-rust](builder-in-rust.md) — typestate's construction-time sibling: set every field
  before the type lets you build
- [parse-dont-validate-in-rust](parse-dont-validate-in-rust.md) — cousin move at the data boundary: encode
  what a check learned into the returned type
- [newtype-in-rust](newtype-in-rust.md) — the unit-level version: distinct types where same-shaped
  values would mix
- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — the meta-verdict: generics and
  move semantics cover the scaffold, so the pattern is a design choice, not a
  library

## References

[^1]: rust-unofficial. *Patterns* (Community Patterns Idea Book) — "Generics as
    Type Classes": Rust "can turn many kinds of programming problems into
    'static typing' problems"; generic parameters "actually change the type";
    the storage-server example whose code path "will know whether a request is
    an NFS request or a BOOTP request", with `FileDownloadRequest<P: ProtoKind>`
    giving the wrong-protocol call a syntax error; builder and Strategy named as
    the alternatives when the split comes from initialization or behavior only:
    <https://github.com/rust-unofficial/patterns/blob/main/src/functional/generics-type-classes.md>
    (MPL-2.0, attributed paraphrase).

[^2]: Williams. *Design Patterns and Best Practices in Rust*, ch10 —
    `ch10/samsa/src/typestate_consumer.rs`: `Consumer<State>` with
    `Disconnected`/`Connected`/`Subscribed`/`Paused` ZST markers, per-state
    `impl` blocks, transitions consuming `self`, and the test documenting
    `receive`/`pause`/`resume` as non-compiling on the wrong states. Repo (MIT),
    ideas adapted with attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>.

[^3]: Williams. *Design Patterns and Best Practices in Rust*, ch11 —
    `ch11/samsa/src/type_classes.rs`: `Activatable`/`Suspendable`/`Cancellable`
    type-class traits whose associated `Output` is the next `Subscription<S>`,
    presented as "enhancing the TypeState pattern". Same repo (MIT).

[^4]: The Rust standard library — `std::marker::PhantomData`: "zero-sized type
    used to mark things that 'act like' they own a `T`", with the layout
    guarantees `size_of::<PhantomData<T>>() == 0` and `align_of == 1`; fieldless
    structs are likewise zero-sized:
    <https://doc.rust-lang.org/std/marker/struct.PhantomData.html>.

[^5]: *Idiomatic Rust* — `ch07/struct-tagging`: `LightBulb<State>` over
    `On`/`Off` markers with `turn_on(self) -> LightBulb<On>`;
    `ch08/session-state-machine`: `Session<State>` where `update_property`
    exists only in `impl Session<Authenticated>`:
    <https://github.com/brndnmtthws/idiomatic-rust-book>.

[^6]: `smlang` docs — "a procedural macro library creating a state machine
    language DSL"; the generated code shown in the docs is a `States` enum, an
    `Events` enum, and `process_event` returning `Result<States, Error>`:
    <https://docs.rs/smlang>.

[^7]: `typed-builder` docs — derive macro emitting a "compile-time checked
    builder": setting a field twice or building with a required field unset is a
    compile error: <https://docs.rs/typed-builder>.

[^8]: blessed.rs — *Crates for experienced Rust developers*; searched 2026-12-30
    for typestate/state-machine entries, none present:
    <https://blessed.rs/crates>.
