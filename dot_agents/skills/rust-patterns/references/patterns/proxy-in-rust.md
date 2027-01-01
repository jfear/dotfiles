<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/proxy-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Proxy in Rust — alive as the gate: implement the service's own trait, decide, then delegate

> TL;DR: Proxy survives intact whenever a service needs a bouncer — the
> rendering is a type that implements the *same trait as the service*, does its
> work (rate limit, auth, cache, lazy construction) inside the trait method, and
> forwards only what passes; and std itself now provides the two most-used
> special cases, the virtual proxy (deferring construction, `LazyLock`) and the
> protection proxy (controlling access, lock guards).

## The pattern (OOP origin)

### Intent

Provide an object that stands in for another object, controlling access to it
and doing its own work — access control, caching, deferral — before (or instead
of) passing the request along.[^1]

### Motivation

A client should not talk to a fragile or expensive service directly: an nginx
front (a reverse-proxy server) for an application server enforces rate limits
and caches responses, so the app only sees admissible traffic; a lazily-built
object is not built until first touch; a remote object gets a local
stand-in.[^1] [^2] The proxy and the real service are interchangeable to the
client because they share the service's interface.

### Structure

```text
  +----------+   same interface    +----------------------+
  | Client   |-------------------> |        Proxy         |
  +----------+                     |  - service ref       |
        ^                          |  - gate state        |
        |    implements            |    (limits, cache)   |
        |                          | + request() {        |
  +----------------+               |     if !gate { deny }|
  |   Subject      |<--------------|     service.request()|
  |  + request()   |               |  }                   |
  +----------------+               +----------------------+
        ^                                     | delegates
  +----------------+                          v
  | RealSubject    |              +----------------------+
  | (the service)  |<------------- | RealSubject reached  |
  +----------------+               |  only through gate   |
                                   +----------------------+
```

### Consequences

Clients stay ignorant of the gate — proxies compose invisibly and add
protection, caching, or latency-hiding without touching callers. The costs: one
more hop per call, the proxy must track the service interface forever, and
clever proxies make behavior surprising ("why is my request 403?").[^1] [^2]

## The Rust rendering

Design-patterns-rust's nginx is the canonical shape: one `trait Server` with
`handle_request`, the bare `Application` implementing it, and `NginxServer`
implementing the *same trait* while holding the application plus a per-URL
rate-limiter map — over-quota requests get `403` without the application ever
being called, allowed ones forward untouched.[^2] The same-trait detail is
load-bearing: it is what makes substitutability a compile-time fact
(`fn client(s: &mut impl Server)` cannot tell them apart), and it is what the
write-time rule encodes — [gate-service-with-proxy-same-trait](../../../rust-review/references/idioms/gate-service-with-proxy-same-trait.md).

A quota gate in front of a remote archive API:

```rust,warn
// The service interface clients code against.
trait ArchiveApi {
    fn fetch(&mut self, sample: &str) -> Result<String, &'static str>;
}

// The real (expensive, fragile) service.
struct SraRemote;

impl ArchiveApi for SraRemote {
    fn fetch(&mut self, sample: &str) -> Result<String, &'static str> {
        Ok(format!("reads of {sample} from remote archive"))
    }
}

// The proxy: same trait as the service, gate work first,
// delegate only what passes.
struct QuotaLimited<S: ArchiveApi> {
    inner: S,
    budget: usize,
}

impl<S: ArchiveApi> QuotaLimited<S> {
    fn new(inner: S, budget: usize) -> Self {
        Self { inner, budget }
    }
}

impl<S: ArchiveApi> ArchiveApi for QuotaLimited<S> {
    fn fetch(&mut self, sample: &str) -> Result<String, &'static str> {
        if self.budget == 0 {
            return Err("quota exhausted");
        }
        self.budget -= 1;
        self.inner.fetch(sample)
    }
}

// Clients hold the trait, never the service class.
fn pull(api: &mut impl ArchiveApi, samples: &[&str]) -> Vec<String> {
    samples.iter().filter_map(|s| api.fetch(s).ok()).collect()
}

fn main() {
    let mut api = QuotaLimited::new(SraRemote, 2);
    let got = pull(&mut api, &["rna-001", "rna-002", "rna-003"]);
    assert_eq!(got.len(), 2); // third fetch denied before the service
    assert!(api.fetch("rna-004").is_err());
    println!("one ArchiveApi to the client; the gate is invisible");
}
```

Why the rendering takes this shape: the interface is a trait any type may claim,
so "stands in for the service" costs no inheritance — a generic wrapper
(`QuotaLimited<S>`) keeps static dispatch (calls resolve to the concrete type at
compile time), a `Box<dyn ArchiveApi>` layer allows runtime stacking like
middleware. Note the family boundary: a wrapper that *adds* behavior to every
call decorates ([decorator-in-rust](decorator-in-rust.md)); one that *decides whether the call
happens* proxies.[^1]

## When it earns its keep

- Rate limits, auth, quotas, feature flags around a service — the nginx case:
  the front decides, the app is untouched by the policy code.[^2]
- A caching or memoizing front: check the cache, delegate on miss.
- Remote or expensive services need a local stand-in with the same signature, so
  callers compile against the interface and the deployment shape can change
  underneath.
- Stacking gates as middleware: `Box<dyn ArchiveApi>` layers compose the way
  std's I/O wrappers stack in [decorator-in-rust](decorator-in-rust.md).

## When the language ate it

Two of the proxy specializations named in the Gang of Four (GoF) patterns book
were so useful that std absorbed them as plain library types. The *virtual
proxy* — defer construction, substitute transparently on first touch — is
`LazyLock`: the closure runs exactly once, on first deref, and every later use
is the built value.[^3] The *protection proxy* — reach the value only while some
check holds — is the guard pattern of the standard synchronization and cell
types: `Mutex` hands out a `MutexGuard` that is the only way to touch the data,
and releases on drop.[^4] No wrapper type or trait is written for these; the
remaining proxy work is the policy layer above.

```rust,warn
use std::sync::atomic::{AtomicU8, Ordering};
use std::sync::LazyLock;

static BUILDS: AtomicU8 = AtomicU8::new(0);

// GoF's virtual proxy — construct lazily, stand in transparently —
// is now a std type: the closure runs exactly once, on first deref.
static REF_INDEX: LazyLock<Vec<u32>> = LazyLock::new(|| {
    BUILDS.fetch_add(1, Ordering::SeqCst);
    (0..1_000).collect()
});

fn main() {
    // Nothing built until this line; two accesses, one build.
    assert_eq!(REF_INDEX.len(), 1_000);
    assert_eq!(REF_INDEX.iter().rev().next(), Some(&999));
    assert_eq!(BUILDS.load(Ordering::SeqCst), 1);
    println!("LazyLock: the virtual proxy, in std, no ceremony");
}
```

## Related

- [gate-service-with-proxy-same-trait](../../../rust-review/references/idioms/gate-service-with-proxy-same-trait.md) — the write-time rule: same trait as
  the service, gate before delegating
- [decorator-in-rust](decorator-in-rust.md) — same wrapping mechanics; decorator augments every
  call, proxy decides whether the call happens
- [adapter-in-rust](adapter-in-rust.md) — wrapping sibling that changes the interface rather than
  gating it
- [facade-in-rust](facade-in-rust.md) — a front that simplifies the interface instead of guarding
  the same one
- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — std's `LazyLock` and guards ate
  the two most common proxy kinds wholesale

## References

[^1]: Gamma, Helm, Johnson, Vlissides. *Design Patterns: Elements of Reusable
    Object-Oriented Software*. Addison-Wesley, 1994. ISBN 0-201-63361-2.
    (Intent, substitute-with-control motivation, proxy varieties — remote,
    virtual, protection, caching — and consequences.)

[^2]: RefactoringGuru/design-patterns-rust — `structural/proxy`: nginx in front
    of an application server — one `trait Server`, `NginxServer` holding the
    application plus a per-URL rate limiter, denied requests answered `403`
    without reaching the service:
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/structural/proxy>
    — ideas paraphrased only (CC BY-NC-ND 4.0).

[^3]: Rust std docs — `LazyLock`: static initialization through a closure run on
    first dereference, exactly once:
    <https://doc.rust-lang.org/std/sync/struct.LazyLock.html>.

[^4]: Rust std docs — `Mutex`/`MutexGuard`: the guarded value is reachable only
    through the lock guard, which releases on drop:
    <https://doc.rust-lang.org/std/sync/struct.Mutex.html>.
