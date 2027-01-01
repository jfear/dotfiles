<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/render-observer-as-closure-or-trait-bus.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Render Observer as a closure registry or a `Weak` observer bus

> TL;DR: subscribers are function values in an event-keyed map, or
> `Arc<dyn Observer>` handles that the bus stores as non-owning `Weak`
> references; either way a subscriber must be removable — by id, by pointer
> equality, or simply by dropping it — or the bus leaks its observers.

## Use when / avoid when

Use when:

- One state change must fan out to several consumers the subject does not know:
  Design Patterns and Best Practices in Rust (DPBP) ch8's calculator notifies a
  display, a logger, a history, and a dependent-variable observer from a single
  `notify`.
- Subscribers are bare functions or small lambdas: design-patterns-rust
  registers "a function as a callable object", subscribers are "either a lambda
  function or an explicit function" keyed per event, and explicit functions
  "could be also unsubscribed (although, there could be limitations for some
  function types)".
- The bus may outlive its subscribers or must cross threads: give the trait
  `Observer: Send + Sync` (values safe to move/share across threads; DPBP's bus
  does) and hold the registry entries as `Weak` (idiomatic-rust-book) so a
  dropped subscriber stops being notified with no detach call.

Avoid when:

- There is exactly one, fixed consumer — call the method; a bus adds a registry,
  erasure (hiding observers behind `dyn Observer`), and a lifetime question that
  nobody needs to answer.
- The notified component must act on the app, not just watch: reactions belong
  in queued commands ([render-command-objects-for-deferred-undo](render-command-objects-for-deferred-undo.md)) or a
  coordinating mediator ([mediator-owns-components-top-down](mediator-owns-components-top-down.md)).
- You have no deregistration story. All three sources provide one — fn-pointer
  equality (design-patterns-rust), `attach` returning a `usize` id with
  `detach(id)` (DPBP ch8), `detach` by `Weak::ptr_eq` or plain `drop` of the
  `Arc` (idiomatic-rust-book) — and a strong `Vec<Box<dyn Observer>>` with none
  of these leaks every observer forever.

## Idiomatic

```rust
use std::collections::HashMap;
use std::sync::{Arc, Mutex, Weak};

// Registry 1 — closures (design-patterns-rust's Publisher shape): the event
// is an enum key and subscribers are callable values, fn items or lambdas.
// `subscribe` hands back an id for removal: comparing fn pointers instead is
// unreliable by design (rustc lints it), which is the README's "limitations
// for some function types". Subscribers return the line they would print so
// this block can assert instead of scraping stdout.
#[derive(Clone, PartialEq, Eq, Hash)]
enum Event {
    Load,
    Save,
}

#[derive(Default)]
struct Publisher {
    events: HashMap<Event, Vec<(usize, Box<dyn Fn(&str) -> String>)>>,
    next_id: usize,
}

impl Publisher {
    fn subscribe(
        &mut self,
        event: Event,
        listener: impl Fn(&str) -> String + 'static,
    ) -> usize {
        let id = self.next_id;
        self.next_id += 1;
        self.events.entry(event).or_default().push((id, Box::new(listener)));
        id
    }
    fn unsubscribe(&mut self, event: Event, id: usize) {
        if let Some(listeners) = self.events.get_mut(&event) {
            listeners.retain(|(registered, _)| *registered != id);
        }
    }
    fn notify(&self, event: &Event, payload: &str) -> Vec<String> {
        match self.events.get(event) {
            Some(listeners) => listeners.iter().map(|(_, f)| f(payload)).collect(),
            None => Vec::new(),
        }
    }
}

fn to_log(path: &str) -> String {
    format!("log: {path}")
}

fn email_admin(path: &str) -> String {
    format!("mail: {path}")
}

// Registry 2 — trait bus (idiomatic-rust-book ch05/observer with the
// `Send + Sync` bound DPBP ch8 puts on its Observer trait): the subject
// stores `Weak`, so an observer is kept alive by its users, never by the bus.
trait Observer: Send + Sync {
    fn observe(&self, state: &str);
}

struct Subject {
    observers: Vec<Weak<dyn Observer>>,
    state: String,
}

impl Subject {
    fn attach(&mut self, observer: &Arc<dyn Observer>) {
        self.observers.push(Arc::downgrade(observer));
    }
    fn detach(&mut self, observer: &Arc<dyn Observer>) {
        let candidate = Arc::downgrade(observer);
        self.observers.retain(|weak| !weak.ptr_eq(&candidate));
    }
    fn set_state(&mut self, state: &str) {
        self.state = state.to_string();
        self.update();
    }
    fn update(&self) {
        self.observers
            .iter()
            .flat_map(|weak| weak.upgrade())
            .for_each(|observer| observer.observe(&self.state));
    }
}

struct Recorder {
    name: &'static str,
    log: Arc<Mutex<Vec<String>>>,
}

impl Observer for Recorder {
    fn observe(&self, state: &str) {
        self.log
            .lock()
            .unwrap()
            .push(format!("{} saw {state}", self.name));
    }
}

fn main() {
    let mut publisher = Publisher::default();
    let reload_id = publisher.subscribe(Event::Load, |path| format!("reload {path}"));
    publisher.subscribe(Event::Save, to_log);
    let mail_id = publisher.subscribe(Event::Save, email_admin);
    assert_eq!(
        publisher.notify(&Event::Save, "a.txt"),
        ["log: a.txt", "mail: a.txt"]
    );
    publisher.unsubscribe(Event::Save, mail_id);
    assert_eq!(publisher.notify(&Event::Save, "a.txt"), ["log: a.txt"]);
    assert_eq!(publisher.notify(&Event::Load, "b.txt"), ["reload b.txt"]);
    publisher.unsubscribe(Event::Load, reload_id);
    assert!(publisher.notify(&Event::Load, "b.txt").is_empty());

    let log = Arc::new(Mutex::new(Vec::new()));
    let ui: Arc<dyn Observer> = Arc::new(Recorder {
        name: "ui",
        log: Arc::clone(&log),
    });
    let audit: Arc<dyn Observer> = Arc::new(Recorder {
        name: "audit",
        log: Arc::clone(&log),
    });
    let mut subject = Subject {
        observers: Vec::new(),
        state: String::new(),
    };
    subject.attach(&ui);
    subject.attach(&audit);
    subject.set_state("on");
    assert_eq!(log.lock().unwrap().join(","), "ui saw on,audit saw on");

    // Drop the last strong handle: no detach needed. The `Weak` entry cannot
    // resurrect the observer and cannot leak it; `update` just skips it.
    drop(audit);
    log.lock().unwrap().clear();
    subject.set_state("mid");
    assert_eq!(log.lock().unwrap().join(","), "ui saw mid");
    assert_eq!(
        subject.observers.iter().filter(|w| w.upgrade().is_some()).count(),
        1
    );

    subject.detach(&ui);
    log.lock().unwrap().clear();
    subject.set_state("off");
    assert!(log.lock().unwrap().is_empty());
    println!("subscribers are values; dead ones cost nothing");
}
```

## Non-idiomatic

```rust
use std::cell::RefCell;
use std::rc::Rc;

// GoF pairs the subject-to-observer list with an observer-to-subject
// back-pointer so the observer can read the subject. Transliterated with
// shared ownership, the two arrows form a cycle neither side can release.
struct Subject {
    state: String,
    observers: Vec<Rc<RefCell<Observer>>>,
}

struct Observer {
    name: String,
    subject: RefCell<Option<Rc<RefCell<Subject>>>>,
}

impl Observer {
    fn update(&self) {
        let subject = self.subject.borrow();
        let subject = subject.as_ref().unwrap().borrow();
        println!("{} saw {}", self.name, subject.state);
    }
}

fn link(subject: &Rc<RefCell<Subject>>, observer: &Rc<RefCell<Observer>>) {
    subject.borrow_mut().observers.push(Rc::clone(observer));
    *observer.borrow_mut().subject.borrow_mut() = Some(Rc::clone(subject));
}

fn notify(subject: &Rc<RefCell<Subject>>) {
    // Clone the list first: holding `borrow()` across the callbacks would
    // make any observer that touches the subject panic.
    let observers = subject.borrow().observers.clone();
    for observer in observers {
        observer.borrow().update();
    }
}

fn main() {
    let subject = Rc::new(RefCell::new(Subject {
        state: "open".to_string(),
        observers: Vec::new(),
    }));
    let observer = Rc::new(RefCell::new(Observer {
        name: "ui".to_string(),
        subject: RefCell::new(None),
    }));
    link(&subject, &observer);

    subject.borrow_mut().state = "ready".to_string();
    notify(&subject);

    let alive = Rc::downgrade(&subject);
    assert_eq!(Rc::strong_count(&subject), 2); // main + the observer's back-pointer
    drop(subject);
    drop(observer);
    // Both owners are gone, yet the graph is still alive: subject and
    // observer keep each other alive — the leak Observer is famous for.
    assert!(alive.upgrade().is_some());
    println!("leaked: subject has {} strong owners after main dropped it", alive.strong_count());
}
```

Worse: the notify works, then nothing can free anything — the assert shows the
subject surviving its own `drop` because the observer's back-pointer and the
subject's list form an `Rc` cycle ([break-rc-cycles-with-weak](break-rc-cycles-with-weak.md)). The
book-idiomatic bus never stores a strong reference at all: idiomatic-rust-book's
`Subject` holds `Vec<Weak<dyn Observer<Subject = Self>>>` (the book's trait
carries a `Subject` associated type, omitted in the snippet above), `attach`
pushes `Arc::downgrade(&observer)`, `detach` retains on `!ptr_eq`, and `update`
`flat_map`s `upgrade()` so dead entries are skipped — dropping the `Arc` *is*
deregistration. The transliteration also moves borrow checking to runtime
(`notify` above must clone the observer list just to avoid a double `borrow_mut`
panic) and `Rc`/`RefCell` are `!Send`, ruling out the cross-thread bus that
makes DPBP ch8 declare `pub trait Observer: Send + Sync`. If observers must be
removed while alive, the sources' answers: an id returned from `attach` (DPBP's
`Subject` trait hands back `usize`; the closure registry above does the same),
or `Weak::ptr_eq` on shared handles — plain fn-pointer equality, as
design-patterns-rust's example uses it, is the README's own flagged ground
("limitations for some function types"): rustc now lints
`unpredictable_function_pointer_comparisons` because fn addresses are not
guaranteed unique, so ids are the honest removal key
([prefer-mut-plumbing-over-rc-refcell](prefer-mut-plumbing-over-rc-refcell.md) for the general default this bus is the
deliberate exception to).

## Related

- [break-rc-cycles-with-weak](break-rc-cycles-with-weak.md) — what the back-pointer cycle needs after the
  fact; the `Weak` registry avoids it structurally
- [prefer-mut-plumbing-over-rc-refcell](prefer-mut-plumbing-over-rc-refcell.md) — the default is `&mut` plumbing; an
  observer bus is where you consciously leave it
- [render-command-objects-for-deferred-undo](render-command-objects-for-deferred-undo.md) — when a notification should
  become a queued action instead
- [mediator-owns-components-top-down](mediator-owns-components-top-down.md) — coordination with arbitration when
  subscribers must answer back
- [use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md) — the erased `Vec` of observers is
  that shape
- [keep-published-types-send-sync](keep-published-types-send-sync.md) — why a shared bus carries the
  `Send + Sync` bound
- [use-visitor-only-for-open-type-sets](use-visitor-only-for-open-type-sets.md) — traversal dispatch versus
  notification dispatch

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book> ,
<https://github.com/RefactoringGuru/design-patterns-rust> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- idiomatic-rust-book — ch05/observer/src/subject.rs: `Subject` holds
  `Vec<Weak<dyn Observer<Subject = Self>>>`; `attach` stores
  `Arc::downgrade(&observer)`, `detach` retains with `!f.ptr_eq(…)`, `update`
  `flat_map`s `o.upgrade()` — callers hold the `Arc`, the bus holds weak
  handles, so drops deregister automatically
- design-patterns-rust — behavioral/observer/README.md: "a convenient way to
  define a subscriber is to have a function as a callable object"; subscribers
  are "either a lambda function or an explicit function", and explicit ones
  "could be also unsubscribed (although, there could be limitations for some
  function types)"
- Design-Patterns-and-Best-Practices-in-Rust —
  ch8/correct-calculator/src/observer.rs: `pub trait Observer: Send + Sync` over
  a `CalculatorEvent` enum; `Subject` trait with
  `attach(Box<dyn Observer>) -> usize`, `detach(observer_id)`, and `notify`
  iterating a `HashMap<usize, Box<dyn Observer>>`; observers share the app
  through `Arc<Mutex<…>>` handles, not by owning it
