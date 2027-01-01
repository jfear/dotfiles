<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/split-bridge-only-when-both-dimensions-vary.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Split a Bridge into two traits only when both dimensions genuinely vary

> TL;DR: a Bridge is an abstraction hierarchy over an implementation trait —
> correct when remotes AND devices each vary (M + N types cover M × N), and pure
> forwarding tax when either side has exactly one shape; then keep one flat
> trait.

## Use when / avoid when

Use the two-level split when:

- Both hierarchies vary and must combine: design-patterns-rust's `Remote`
  dimension (`BasicRemote`, `AdvancedRemote`) times its `Device` dimension
  (`Tv`, `Radio`) — "the same remotes can work with different devices and vice
  versa", and a new class on one side lands "without touching the code of the
  opposite hierarchy".
- You want the M × N matrix without the M × N code: implement the remote
  behavior once against `trait Device` and make each remote
  `struct BasicRemote<D: Device>` — static dispatch, no box, the "generic over
  an impl trait" rendering ([prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md)).

Avoid the split (keep one flat trait) when:

- Only the implementation side varies — Design Patterns and Best Practices in
  Rust (DPBP) ch8 deleted ch6's `DisplayImplementation` trait entirely: with a
  single display abstraction, `ConsoleDisplay` just implements `trait Display`
  directly. The second trait was forwarding tax: every new message had to be
  added to two traits and two impls, and every call crossed two dispatches.
- The "abstraction" is a bare delegate over one method — that is Strategy
  ([render-strategy-as-trait-or-closure](render-strategy-as-trait-or-closure.md)) or plain boxing, not a Bridge, and
  it names a pattern where a call would do
  ([simple-factory-function-returns-enum-or-dyn](simple-factory-function-returns-enum-or-dyn.md) for the same ceremony-check).

This rule is contested (*Bridge split*): design-patterns-rust and DPBP ch6 build
the two-level Bridge; DPBP ch8 flattens the Display bridge — and, the
disagreement being internal to the book as well, ch8 keeps the two-level
`Evaluator { strategy: Box<dyn EvaluationStrategy> }` while doing it. The
reading that fits all three sources: the test is per-seam — split where both
sides fork (ch8 kept the evaluator split because Standard and Optimizing
evaluators fork under one Evaluator), flatten where one side is a lone type.

## Idiomatic

```rust
// Both dimensions vary: remotes fork (basic vs advanced), devices fork
// (volume ceilings differ). The remote behavior is written once against
// `trait Device`, so 2 + 2 types cover 2 x 4 uses. design-patterns-rust's
// device/ and remotes/ module split is inlined as mods here — the idiom is
// the shape, not the filesystem.
mod device {
    pub trait Device {
        fn is_enabled(&self) -> bool;
        fn enable(&mut self);
        fn disable(&mut self);
        fn volume(&self) -> u8;
        fn set_volume(&mut self, percent: u8);
    }

    pub struct Tv {
        enabled: bool,
        volume: u8,
    }

    pub struct Radio {
        enabled: bool,
        volume: u8,
    }

    impl Tv {
        pub fn new() -> Self {
            Self { enabled: false, volume: 30 }
        }
    }

    impl Radio {
        pub fn new() -> Self {
            Self { enabled: false, volume: 40 }
        }
    }

    impl Device for Tv {
        fn is_enabled(&self) -> bool {
            self.enabled
        }
        fn enable(&mut self) {
            self.enabled = true;
        }
        fn disable(&mut self) {
            self.enabled = false;
        }
        fn volume(&self) -> u8 {
            self.volume
        }
        fn set_volume(&mut self, percent: u8) {
            self.volume = percent.min(100);
        }
    }

    impl Device for Radio {
        fn is_enabled(&self) -> bool {
            self.enabled
        }
        fn enable(&mut self) {
            self.enabled = true;
        }
        fn disable(&mut self) {
            self.enabled = false;
        }
        fn volume(&self) -> u8 {
            self.volume
        }
        fn set_volume(&mut self, percent: u8) {
            self.volume = percent.min(50);
        }
    }
}

mod remote {
    use super::device::Device;

    pub trait HasMutableDevice<D: Device> {
        fn device(&mut self) -> &mut D;
    }

    // Abstraction: written once, against the implementation trait only.
    pub trait Remote<D: Device>: HasMutableDevice<D> {
        fn power(&mut self) {
            if self.device().is_enabled() {
                self.device().disable();
            } else {
                self.device().enable();
            }
        }
        fn volume_up(&mut self) {
            let volume = self.device().volume();
            self.device().set_volume(volume + 10);
        }
    }

    pub struct BasicRemote<D: Device> {
        device: D,
    }

    pub struct AdvancedRemote<D: Device> {
        device: D,
    }

    impl<D: Device> BasicRemote<D> {
        pub fn new(device: D) -> Self {
            Self { device }
        }
    }

    impl<D: Device> HasMutableDevice<D> for BasicRemote<D> {
        fn device(&mut self) -> &mut D {
            &mut self.device
        }
    }

    impl<D: Device> Remote<D> for BasicRemote<D> {}

    impl<D: Device> AdvancedRemote<D> {
        pub fn new(device: D) -> Self {
            Self { device }
        }
        pub fn mute(&mut self) {
            self.device.set_volume(0);
        }
    }

    impl<D: Device> HasMutableDevice<D> for AdvancedRemote<D> {
        fn device(&mut self) -> &mut D {
            &mut self.device
        }
    }

    impl<D: Device> Remote<D> for AdvancedRemote<D> {}
}

use device::{Device, Radio, Tv};
use remote::{AdvancedRemote, BasicRemote, HasMutableDevice, Remote};

fn main() {
    let mut basic_tv = BasicRemote::new(Tv::new());
    assert!(!basic_tv.device().is_enabled());
    basic_tv.power();
    assert!(basic_tv.device().is_enabled());
    basic_tv.volume_up();
    assert_eq!(basic_tv.device().volume(), 40);

    // Same remote code, different device: Radio's ceiling clamps the call.
    let mut advanced_radio = AdvancedRemote::new(Radio::new());
    advanced_radio.power();
    advanced_radio.volume_up();
    assert_eq!(advanced_radio.device().volume(), 50);
    advanced_radio.mute();
    assert_eq!(advanced_radio.device().volume(), 0);

    let mut advanced_tv = AdvancedRemote::new(Tv::new());
    advanced_tv.power();
    advanced_tv.power();
    assert!(!advanced_tv.device().is_enabled());
    println!("two axes vary independently; no M x N classes");
}
```

`Remote<D>` is generic over the implementation trait and its default methods
talk only to `Device` — that is the whole Bridge: the abstraction's code is
written once, and each `D` instantiation reuses it. There is no
`Box<dyn Device>` here because the caller picks the device at compile time; box
the seam only if the device is chosen at runtime
([prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md)). DPBP ch6 builds exactly
this two-level shape at runtime — `trait Display` over
`trait DisplayImplementation`, `Evaluator` over `trait EvaluationStrategy` — so
the sources agree on the machinery; they disagree on where it earns its keep.

## Non-idiomatic

```rust
// DPBP ch6's display seam, reduced: two traits and a box, but exactly one
// abstraction type. Every message crosses the seam twice; nothing forks.
trait DisplayImplementation {
    fn display_text(&self, text: &str) -> String;
    fn display_formatted(&self, value: f64) -> String;
}

trait Display {
    fn show_result(&self, result: f64) -> String;
    fn show_error(&self, error: &str) -> String;
}

struct CalculatorDisplay {
    implementation: Box<dyn DisplayImplementation>,
}

impl CalculatorDisplay {
    fn new(implementation: Box<dyn DisplayImplementation>) -> Self {
        Self { implementation }
    }
}

impl Display for CalculatorDisplay {
    fn show_result(&self, result: f64) -> String {
        self.implementation.display_formatted(result)
    }
    fn show_error(&self, error: &str) -> String {
        self.implementation.display_text(&format!("Error: {error}"))
    }
}

struct ConsoleDisplay;

impl DisplayImplementation for ConsoleDisplay {
    fn display_text(&self, text: &str) -> String {
        format!("[text] {text}")
    }
    fn display_formatted(&self, value: f64) -> String {
        format!("[num] {value}")
    }
}

fn main() {
    let display = CalculatorDisplay::new(Box::new(ConsoleDisplay));
    assert_eq!(display.show_result(2.5), "[num] 2.5");
    assert_eq!(display.show_error("boom"), "[text] Error: boom");
}
```

Worse: `CalculatorDisplay` is the only implementor of `Display`, so the seam
separates one type from its own methods. Adding a `show_prompt` message means
touching `Display`, `CalculatorDisplay`, `DisplayImplementation`, *and* every
implementation — four sites where the flat version needs one — and every call
now goes through a heap-allocated `Box<dyn DisplayImplementation>` to reach a
forwarding layer that decides nothing. DPBP ch8 ran this experiment on itself
and deleted the trait: its `bridge.rs` declares one `Display: Send + Sync` and
has `ConsoleDisplay` implement it directly. Fair to the split's defenders — and
to ch8's own `Evaluator { strategy: Box<dyn EvaluationStrategy> }`, which keeps
the identical two-level shape — the "extra" trait is what lets both evolve alone
when the implementation side forks under a shared abstraction (Standard vs
Optimizing evaluators); the failure is applying the shape before checking that
it does.

## Related

- [prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) — the same test one level
  up: generic over the impl trait here, `dyn` only for runtime choice
- [model-trait-outputs-as-associated-types](model-trait-outputs-as-associated-types.md) — the sibling way to relate two
  trait dimensions when the pairing is 1:1, not M × N
- [declare-supertrait-bounds](declare-supertrait-bounds.md) — `Remote<D>: HasMutableDevice<D>` is the
  plumbing constraint made explicit
- [render-adapter-over-local-target-trait](render-adapter-over-local-target-trait.md) — one trait over a foreign shape;
  Bridge is two traits over your own two axes
- [render-decorator-as-wrapping-impl](render-decorator-as-wrapping-impl.md) — wraps the same trait to add behavior;
  Bridge swaps the bottom half
- [simple-factory-function-returns-enum-or-dyn](simple-factory-function-returns-enum-or-dyn.md) — the same "does this seam
  have more than one resident?" check at construction

## Sources

Upstream: <https://github.com/RefactoringGuru/design-patterns-rust> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- design-patterns-rust — structural/bridge/README.md: "Bridge divides business
  logic or huge type into separate type hierarchies that can be developed
  independently"; "the same remotes can work with different devices and vice
  versa"; new classes land "without touching the code of the opposite
  hierarchy".
- design-patterns-rust — structural/bridge/remotes/mod.rs, device/mod.rs:
  `trait Remote<D: Device>: HasMutableDevice<D>` with default methods (`power`,
  `volume_up`, …) talking only to `trait Device`;
  `BasicRemote<D>`/`AdvancedRemote<D>` are empty impls — the M + N payoff in
  type form.
- Design-Patterns-and-Best-Practices-in-Rust —
  ch6/correct-calculator/src/bridge.rs: the two-level Bridge twice over —
  `trait Display` (abstraction) over `trait DisplayImplementation`
  (`CalculatorDisplay { implementation: Box<dyn DisplayImplementation> }`,
  Console/Html/Json implementors) and
  `Evaluator { strategy: Box<dyn EvaluationStrategy> }` with Standard/Optimizing
  implementors.
- Design-Patterns-and-Best-Practices-in-Rust —
  ch8/correct-calculator/src/bridge.rs: the counter-position — the display
  Bridge collapsed into one flat `trait Display: Send + Sync` implemented
  directly by `ConsoleDisplay`, while the file keeps the two-level
  `Evaluator`/`EvaluationStrategy` split: the sources (and the book itself)
  split per-seam, not per-pattern.
