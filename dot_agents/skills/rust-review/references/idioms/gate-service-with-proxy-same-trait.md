<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/gate-service-with-proxy-same-trait.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Render Proxy as a type implementing the service trait that gates before delegating

> TL;DR: the proxy is a *substitute* for the service — it implements the same
> trait as the thing behind it, does its gate work (rate limit, auth, caching)
> in the trait method, and forwards only what passes; clients never learn which
> side of the gate they are talking to.

## Use when / avoid when

Use when:

- Something must happen before every request but is not the service's job —
  design-patterns-rust's model is Nginx in front of an application server:
  "controlled access", "rate limiting", "request caching", each done in the
  proxy and only then "passes the request to a service object".
- Existing client code must keep working untouched when the gate appears —
  because the proxy `impl Server` exactly like the service does, swapping one
  for the other is a construction-site change, not a refactor of callers.
- The gate needs its own state (counters, caches, credentials) beside the
  delegate: design-patterns-rust's `NginxServer` carries `max_allowed_requests`
  and a `rate_limiter: HashMap<String, u32>` next to `application: Application`.

Avoid when:

- The wrapper adds behavior to the result rather than deciding whether the call
  happens — that is a decorator ([render-decorator-as-wrapping-impl](render-decorator-as-wrapping-impl.md)); a
  wrapper that *changes the interface* is an adapter
  ([render-adapter-over-local-target-trait](render-adapter-over-local-target-trait.md)).
- There is exactly one call site and one gate condition — an `if` in that call
  site beats a type; the proxy earns its keep when many clients share the gate.
- The service trait cannot stay object-safe but clients need `Box<dyn _>`
  ([keep-public-traits-object-safe](keep-public-traits-object-safe.md)).

## Idiomatic

```rust,run
use std::collections::HashMap;

// One interface for both sides of the gate. design-patterns-rust splits this
// into server.rs plus server/nginx.rs and server/application.rs modules; the
// block inlines the same shape in one file — the idiom is the shape, not the
// filesystem.
trait Server {
    fn handle_request(&mut self, url: &str) -> u16;
}

struct Application;

impl Server for Application {
    fn handle_request(&mut self, url: &str) -> u16 {
        if url == "/app/status" {
            200
        } else {
            404
        }
    }
}

struct NginxProxy {
    application: Application,
    max_allowed_requests: u32,
    rate_limiter: HashMap<String, u32>,
}

impl NginxProxy {
    fn new() -> Self {
        Self {
            application: Application,
            max_allowed_requests: 2,
            rate_limiter: HashMap::default(),
        }
    }
}

// The whole pattern is this line: the proxy implements the service's trait.
impl Server for NginxProxy {
    fn handle_request(&mut self, url: &str) -> u16 {
        let rate = self.rate_limiter.entry(url.to_string()).or_insert(1);
        if *rate > self.max_allowed_requests {
            return 403;
        }
        *rate += 1;
        self.application.handle_request(url)
    }
}

// One client body, written against the trait, not against a concrete side.
fn client(server: &mut dyn Server) -> Vec<u16> {
    (0..3)
        .map(|_| server.handle_request("/app/status"))
        .collect()
}

fn main() {
    assert_eq!(client(&mut Application), vec![200, 200, 200]);
    assert_eq!(client(&mut NginxProxy::new()), vec![200, 200, 403]);
    println!("same client, gated third request: 403");
}
```

The proof is that `client` appears once: `Vec<Box<dyn Server>>`, a stored
`&mut dyn Server`, a generic `impl Server` parameter — none of them can tell
`Application` from `NginxProxy`, which is what "substitute for a real service
object" means operationally. The `403` turn on the third identical call mirrors
design-patterns-rust's own execution result. When the client is generic
(`impl Server`) the gate costs no vtable (the runtime method-dispatch table) at
all, since both types monomorphize — each generic use compiles a copy
specialized to `Application` or `NginxProxy`
([prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md)); the `dyn` version above is
the form that lets the choice stay a runtime one.

## Non-idiomatic

```rust
use std::collections::HashMap;

trait Server {
    fn handle_request(&mut self, url: &str) -> u16;
}

struct Application;

impl Server for Application {
    fn handle_request(&mut self, url: &str) -> u16 {
        if url == "/app/status" {
            200
        } else {
            404
        }
    }
}

// The gate exists, but as its own API: `handle_checked`, not `impl Server`.
struct RateGate {
    application: Application,
    seen: HashMap<String, u32>,
}

impl RateGate {
    fn new() -> Self {
        Self {
            application: Application,
            seen: HashMap::default(),
        }
    }

    fn handle_checked(&mut self, url: &str) -> u16 {
        let count = self.seen.entry(url.to_string()).or_insert(1);
        if *count > 2 {
            return 403;
        }
        *count += 1;
        self.application.handle_request(url)
    }
}

// Gating is no longer transparent, so every client needs a parallel body.
fn client_direct(server: &mut dyn Server) -> Vec<u16> {
    (0..3)
        .map(|_| server.handle_request("/app/status"))
        .collect()
}

fn client_gated(gate: &mut RateGate) -> Vec<u16> {
    (0..3)
        .map(|_| gate.handle_checked("/app/status"))
        .collect()
}

fn main() {
    assert_eq!(client_direct(&mut Application), vec![200, 200, 200]);
    assert_eq!(client_gated(&mut RateGate::new()), vec![200, 200, 403]);
    println!("same 403, bought with a duplicated client");
}
```

Worse: the gate works but is not a `Server`, so it cannot be handed to anything
already written against the trait — the client body is copied, and the copy
drifts the moment the original grows. A `Vec<Box<dyn Server>>` cannot hold it,
tests cannot exercise the gated path by swapping in a value, and turning the
gate on at a call site means editing that call site instead of choosing a
different value. Keeping the trait is precisely the difference between the two
blocks: one method implemented twice (gate then delegate, versus delegate) costs
one `impl`; dropping it costs every consumer.

## Related

- [render-decorator-as-wrapping-impl](render-decorator-as-wrapping-impl.md) — same-trait wrapping mechanic, opposite
  intent: decorators add behavior around the result, proxies decide whether the
  call happens
- [render-adapter-over-local-target-trait](render-adapter-over-local-target-trait.md) — the wrapper that changes the
  interface instead of preserving it
- [keep-public-traits-object-safe](keep-public-traits-object-safe.md) — the shared `Server` trait must stay
  object-safe for clients holding `&mut dyn Server`
- [prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) — generic vs erased clients
  decide whether the gate is compiled per type or chosen at runtime
- [simple-factory-function-returns-enum-or-dyn](simple-factory-function-returns-enum-or-dyn.md) — the construction site where
  "behind the gate or not" is actually decided

## Sources

Upstream: <https://github.com/RefactoringGuru/design-patterns-rust>

- design-patterns-rust — structural/proxy/README.md: Proxy as "an object that
  acts as a substitute for a real service object used by a client", receiving
  requests, doing "access control, caching, etc." and then passing them on; the
  Nginx example (controlled access, rate limiting, request caching) and its
  execution result where the third repeated `/app/status` returns 403.
- design-patterns-rust — structural/proxy/server/nginx.rs: `NginxServer` owning
  `application: Application` plus `max_allowed_requests: u32` and
  `rate_limiter: HashMap<String, u32>`, with `impl Server for NginxServer`
  gating via `check_rate_limiting` — returning `(403, "Not Allowed")` on excess
  and forwarding `handle_request` to the application otherwise (the delegate
  satisfies the same `Server` trait the proxy imports).
