<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/singleton-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Singleton in Rust — repudiated as architecture, exact as mechanism: pass the value, and let `OnceLock` be the last resort

> TL;DR: Rust implements the GoF (Gang of Four) mechanism perfectly
> (`OnceLock`/`Mutex` statics, no `unsafe`) and Rust culture still says no: the
> pattern's global access point is treated as a design smell to be threaded
> through arguments, surviving only behind macro and callback signatures that
> cannot take a parameter.

## The pattern (OOP origin)

### Intent

Ensure a class has only one instance, and provide a global access point to
it.[^1]

### Motivation

Some things read like nouns but act like processes: one printer spool, one file
system, one window manager, one log sink. GoF's motivation is control — restrict
access, enforce uniqueness — plus convenience: anywhere in the program can reach
the instance through `Singleton::instance()` without threading it.[^1]

### Structure

```text
        +----------------------------------+
        |            Singleton             |
        +----------------------------------+
        | - static instance: Singleton     |  the one instance,
        | - Singleton()  «private»         |  ctor locked down
        +----------------------------------+
        | + static instance(): Singleton   |<-+ every client reaches
        +----------------------------------+  | the same way, from
                                              | anywhere, invisibly
        +----------------------------------+  |
        |           Clients                |--+
        |  Singleton::instance()->op()     |
        +----------------------------------+
```

### Consequences

Uniqueness is enforced by the type, and access is universal — which is precisely
the cost: every client gains a hidden dependency the signature does not mention,
unit tests cannot run two instances side by side, and the globally reachable
mutable state couples every module to every other.[^1] GoF themselves spend
paragraphs on the pattern's notoriety for a reason.

## The Rust rendering

Mechanically, Rust delivers the pattern without ceremony. A `static` plus
`OnceLock` gives lazy, exactly-once initialization;[^5] a `Mutex` inside the
static keeps the instance mutable without `unsafe`; since Rust 1.63 `Mutex::new`
is `const`, so even the empty-start case needs no lazy machinery.[^2] The naive
Rust spelling — `static mut` — is the one form the language refuses: every read
and write of a `static mut` requires an `unsafe` block and concurrent access is
undefined behaviour, which is why modern rustc warns on it outright.[^6]

```rust,warn
use std::sync::Mutex;
use std::sync::OnceLock;

struct RunRegistry {
    runs: Vec<String>,
}

impl RunRegistry {
    // The GoF mechanism, spelled in std: one instance, lazily created,
    // globally reachable, mutable only through the lock.
    fn global() -> &'static Mutex<RunRegistry> {
        static REGISTRY: OnceLock<Mutex<RunRegistry>> = OnceLock::new();
        REGISTRY.get_or_init(|| Mutex::new(RunRegistry { runs: Vec::new() }))
    }

    fn register(&mut self, run_id: &str) {
        self.runs.push(run_id.to_string());
    }
}

fn main() {
    RunRegistry::global().lock().unwrap().register("rna-001");
    RunRegistry::global().lock().unwrap().register("dna-002");

    let guard = RunRegistry::global().lock().unwrap();
    assert_eq!(guard.runs, ["rna-001", "dna-002"]);

    // Exactly one instance: every access yields the same address.
    let a = RunRegistry::global() as *const Mutex<RunRegistry>;
    let b = RunRegistry::global() as *const Mutex<RunRegistry>;
    assert_eq!(a, b);
    println!("one RunRegistry, initialized on first touch");
}
```

Whether that mechanism should ever be *used* is where the sources split.

*(contested)* **Position one — the pattern is not OK, even made safe.**
Rendering.Guru's singleton directory states the direct translation of GoF's
"global mutable object" is a `static mut` item — unsafe by Rust's lights — and
its recommended safe implementation is to use no global variables at all and
pass everything through function arguments.[^2] Williams dramatizes the same
verdict in code: the "bad calculator" keeps variables, history and last result
in `lazy_static!` mutexes behind free functions, then refactors to an owned
`Calculator` with the state passed in, listing the costs: untestable in
isolation, thread-safety surface, hard to reason about, tight coupling.[^3] His
chapter-5 successor file is literally titled "Configuration (alternative to
Singleton)": a `CalculatorConfig` with `Default` and named factory variants,
shared by whoever holds it.[^3]

**Position two — the global access point is sometimes structurally unavoidable,
and then the mechanism is the answer.** The same Rendering.Guru directory keeps
a `logger` example because the Rust logging subsystem is essentially implemented
as a singleton: a logging macro's call signature cannot carry a logger
parameter, so one global sink — set up via `OnceLock`/`Mutex` — is the
design.[^4] The safe-static menu in the ecosystem literature (`OnceLock`,
`thread_local!`, boxed `Lazy`) exists because macro and C-callback seams keep
forcing the question.[^6]

The positions agree on an ordering — inject by default, never the first shape —
and disagree only on the tail: Position two keeps a static as the last resort;
Position one recommends avoiding globals altogether.

## When it earns its keep

- The access point genuinely cannot take an argument: a `log`-style macro, a
  third-party callback with a fixed signature, an interner (a shared-value
  deduplicator) used from `Display` impls that cannot thread state.
- True process constants with expensive setup: a compiled regex table, a
  read-only font atlas — initialize once with `OnceLock<T>` (no `Mutex` needed,
  the value stays immutable) and hand out `&'static T`.
- Per-thread state behind a fixed-signature API: `thread_local!` gives each
  thread its own instance without a lock.[^6]

## When the language ate it

The pattern's other half — *enforced* uniqueness — is what Rust culture eats,
not its compiler. Constructors are ordinary associated functions, so "private
constructor" is just module privacy; nothing stops a `main` from creating
another instance — and that freedom is treated as the point: two independent
calculator runs, two tests, two sessions each get fresh state, which the GoF
contract forbids.[^1] [^3] The replacement idiom is dependency injection by
plain plumbing: build the config or registry once in `main`, pass `&Config` (or
inject it at construction) into every function that needs it, and let signatures
state the dependency.[^3] The rule-level versions of both halves — refuse the
global, and initialize the unavoidable static safely — live in
[avoid-global-mutable-state](../../../rust-review/references/idioms/avoid-global-mutable-state.md) and [lazy-init-globals-with-once-lock](../../../rust-review/references/idioms/lazy-init-globals-with-once-lock.md).

In code, the dependency enters through the constructor:

```rust
struct QcThresholds {
    min_qual: u8,
    min_len: u16,
}

struct QcTool {
    thresholds: QcThresholds, // injected once at construction; no static in sight
}

impl QcTool {
    fn new(thresholds: QcThresholds) -> Self {
        QcTool { thresholds }
    }

    fn verdict(&self, qual: u8, len: u16) -> bool {
        qual >= self.thresholds.min_qual && len >= self.thresholds.min_len
    }
}

fn main() {
    // Two runs, two states: the isolation the GoF contract forbids is
    // Rust's default.
    let strict = QcTool::new(QcThresholds {
        min_qual: 30,
        min_len: 100,
    });
    let loose = QcTool::new(QcThresholds {
        min_qual: 10,
        min_len: 50,
    });
    assert!(!strict.verdict(20, 80));
    assert!(loose.verdict(20, 80));
    println!("injected thresholds: the dependency is in the type, not the room");
}
```

The dependency is in the type; the global access point has nothing left to do.

## Related

- [avoid-global-mutable-state](../../../rust-review/references/idioms/avoid-global-mutable-state.md) — position one as a write-time rule: thread
  state through arguments
- [lazy-init-globals-with-once-lock](../../../rust-review/references/idioms/lazy-init-globals-with-once-lock.md) — position two's mechanics:
  `OnceLock`/`Mutex`, never `static mut`
- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — privacy and associated functions
  eat the enforcement half
- [intern-shared-immutable-state-with-rc](../../../rust-review/references/idioms/intern-shared-immutable-state-with-rc.md) — shared read-only state without any
  global at all
- [prototype-in-rust](prototype-in-rust.md) — the sibling creational pattern the language absorbed
  whole

## References

[^1]: Gamma, Helm, Johnson, Vlissides. *Design Patterns: Elements of Reusable
    Object-Oriented Software*. Addison-Wesley, 1994. ISBN 0-201-63361-2.
    (Intent, printer-spool motivation, hidden-dependency and testability
    consequences.)

[^2]: RefactoringGuru/design-patterns-rust — `creational/singleton`: the
    `how-to-create` directory (`static mut` as the direct translation and its
    `unsafe` cost; `once.rs`/`mutex.rs` for `OnceCell`/`OnceLock` + `Mutex` and
    the const `Mutex::new` since Rust 1.63; the local-state section recommending
    no globals at all) and `logger` (the Rust logging subsystem as the
    real-world singleton):
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/creational/singleton>
    — ideas paraphrased only (CC BY-NC-ND 4.0).

[^3]: Williams. *Design Patterns and Best Practices in Rust*, ch4–ch5 —
    `ch4/bad-calculator/src/global_state.rs` (`lazy_static!` mutexes, then the
    owned-`Calculator` refactor) and `ch5/correct-calculator/src/config.rs`
    ("Configuration (alternative to Singleton)"; a `static CONFIG: OnceLock<…>`
    kept only as the labeled last resort). Repo (MIT), ideas adapted with
    attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>.

[^4]: RefactoringGuru/design-patterns-rust — `creational/singleton/logger`: a
    crate-wide log level behind accessor functions, modeling how the `log`
    crate's global sink works:
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/creational/singleton/logger>
    — ideas paraphrased only (CC BY-NC-ND 4.0).

[^5]: Rust std docs — `OnceLock`: thread-safe, write-once, lazily initialized
    storage for a `static`:
    <https://doc.rust-lang.org/std/sync/struct.OnceLock.html>.

[^6]: Brandon Williams (maintainer of the *Idiomatic Rust* book examples) —
    global-variables menu: `thread_local!` with `Rc<RefCell<…>>`, `Lazy`,
    `OnceCell::get_or_init`; `static mut` reserved for `unsafe`:
    <https://github.com/brndnmtthws/idiomatic-rust-book/blob/main/book/ch04-global-vars/src/main.rs>.
