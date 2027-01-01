<!-- Vendored from the pkm vault: notes/sans-io-in-rust.md (vault 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note, never this copy. -->

# Sans-I/O in Rust — no syscalls and no clock reads inside the machine: bytes and instants go in, effects come out as values for a driver you write; every serious Rust transport library is built this way, and your CLI isn't

> TL;DR: a sans-I/O library implements a protocol over bytes and passed-in time
> only — it never touches a socket, a thread, or the clock, so the same state
> machine serves blocking code, any async runtime, and a test harness that
> time-travels; the production Rust evidence (quinn-proto, str0m) is
> overwhelming because Rust's `&mut self` ownership fits the shape exactly — but
> it is a discipline for protocol boundaries, not an application architecture,
> and the driver it hands you is real code with real bugs.

## The design (origin)

The name comes from Brett Cannon's *Network protocols, sans I/O* site (2016),
which collected Python protocol libraries performing **no** I/O — not "I/O
abstracted behind a trait", but none: the library operates on bytes, the caller
drives the interaction.[^1] The rationale was a one-word *reusability*: strip
I/O out of a protocol implementation and the same code serves synchronous and
asynchronous callers alike, at a moment the Python world was migrating to
`async`/`await` head-first.[^1] Cory Benfield's lineage runs earlier —
`hyper-h2` ("The New Hyper", 2015) did no I/O so it could run under gevent,
Twisted, or asyncio, and his PyCon US 2016 talk is the canonical argument.[^2]

The Rust adoption is where the pattern found its ideal home. Firezone's 2024
post on its `connlib` names the Rust trinity — quinn-proto, Cloudflare's quiche,
str0m — and the vocabulary that now identifies the shape: `handle_input`,
`handle_timeout`, `poll_transmit`, `poll_timeout`.[^3] Its framing: dependency
inversion applied to I/O itself — the policy (what to send) and the
implementation (the socket) both depend on an abstraction (a `Transmit` value),
and an event loop *you* own executes the effects.[^3]

```text
   ┌───────────────────────┐                         ┌──────────────────────┐
   │ driver (yours):       │  handle_input(bytes, t) │ state machine        │
   │ std socket / tokio /  │ ──────────────────────► │ (the library)        │
   │ io_uring / test loop  │  ◄──────────────────────│ no sockets, no clock │
   │                       │  poll_transmit()        │ reads, no threads    │
   │ executes every effect │  poll_timeout()         │                      │
   └───────────────────────┘                         └──────────────────────┘
        side effects run here        only bytes, instants, and effect-values
                                     cross this boundary
```

## The dependency rule

The invariant, stated for the library side: **inside the machine, zero syscalls
and zero reads of the OS clock** — no `std::net`, no `Instant::now()`; every
time-dependent function receives `now: Instant` from its caller, and every side
effect leaves as a value (`Transmit`, event, next wake-up) for the driver to
execute.[^1] [^3] The quinn-proto crate states the rule in its docs verbatim —
"contains no networking code and does not get any relevant timestamps from the
operating system"[^4] — and unlike most architecture rules, this one is
mechanically checkable: a core gate that greps for
`std::net`/`tokio`/`Instant::now` in the machine's sources can enforce it
outright, the same trick `first-the-filter-then-the-generator` uses for FCIS
cores ([fcis-in-rust](fcis-in-rust.md) §Where it shows up).

The control direction is what separates this from a pure core generally: an FCIS
core is *called* and returns effects to its shell (push); a sans-I/O machine
*waits to be driven* — the external world (a datagram arrived, a timer fired)
triggers each step, and the machine answers with what to send and when to be
called again (pull).[^3] The driver knows the transport, never the protocol:
Firezone's loop "doesn't know that it is request-response" — swap the machine,
keep the loop.[^3]

## The Rust Shape

Example honesty: the FASTQ running example doesn't fit — sans-I/O is for waiting
on a network you don't control. The smallest machine that exercises all four
verbs is a handshake with retransmits:

```rust,warn
// The sans-I/O vocabulary: the driver feeds bytes and time in
// (handle_*), the machine says what to send and when to come back
// (poll_*). Inside the machine: no socket, no thread, no clock reads
// — main() is the driver, and that is why it may invent the time.
use std::collections::VecDeque;
use std::time::{Duration, Instant};

const RETRY: Duration = Duration::from_millis(500);
const MAX_TRIES: u8 = 2;

#[derive(Debug, PartialEq)]
enum State {
    Closed,
    AwaitingAck { sent_at: Instant, tries: u8 },
    Open,
}

struct Handshake {
    state: State,
    pending: VecDeque<Vec<u8>>,
}

impl Handshake {
    fn open(&mut self, now: Instant) {
        self.pending.push_back(b"HELLO".to_vec());
        self.state = State::AwaitingAck { sent_at: now, tries: 0 };
    }

    /// The driver calls this for every datagram it reads.
    fn handle_input(&mut self, _now: Instant, bytes: &[u8]) {
        if let State::AwaitingAck { .. } = self.state {
            if bytes == b"ACK" {
                self.state = State::Open;
            }
        }
    }

    /// The driver calls this when `poll_timeout` said to.
    fn handle_timeout(&mut self, now: Instant) {
        let (sent_at, tries) = match self.state {
            State::AwaitingAck { sent_at, tries } => (sent_at, tries),
            State::Open | State::Closed => return,
        };
        if now < sent_at + RETRY {
            return;
        }
        if tries >= MAX_TRIES {
            self.state = State::Closed;
            return;
        }
        self.pending.push_back(b"HELLO".to_vec());
        self.state = State::AwaitingAck { sent_at: now, tries: tries + 1 };
    }

    /// The driver drains this into the socket.
    fn poll_transmit(&mut self) -> Option<Vec<u8>> {
        self.pending.pop_front()
    }

    /// The instant the driver must call `handle_timeout` next, if ever.
    fn poll_timeout(&self) -> Option<Instant> {
        match self.state {
            State::AwaitingAck { sent_at, tries } if tries < MAX_TRIES => {
                Some(sent_at + RETRY)
            }
            _ => None,
        }
    }
}

fn main() {
    let t0 = Instant::now();
    let mut hs = Handshake { state: State::Closed, pending: VecDeque::new() };

    hs.open(t0);
    assert_eq!(hs.poll_transmit().as_deref(), Some(&b"HELLO"[..]));
    assert_eq!(hs.poll_timeout(), Some(t0 + RETRY));

    // A silent peer: exactly MAX_TRIES retransmits, then give up —
    // deterministically, in microseconds, with no network and no sleep.
    hs.handle_timeout(t0 + RETRY);
    assert_eq!(hs.poll_transmit().as_deref(), Some(&b"HELLO"[..]));
    hs.handle_timeout(t0 + 2 * RETRY);
    assert_eq!(hs.poll_transmit().as_deref(), Some(&b"HELLO"[..]));
    hs.handle_timeout(t0 + 3 * RETRY);
    assert_eq!(hs.poll_timeout(), None);
    assert_eq!(hs.state, State::Closed);

    // A fresh machine whose peer answers pays no timeout interest.
    let mut hs = Handshake { state: State::Closed, pending: VecDeque::new() };
    hs.open(t0);
    hs.poll_transmit();
    hs.handle_input(t0 + Duration::from_millis(37), b"ACK");
    assert_eq!(hs.state, State::Open);
    assert_eq!(hs.poll_timeout(), None);
}
```

Why Rust takes this shape (Firezone calls it "a match made in heaven" and the
mechanics are why): a sans-I/O machine has no tasks, so ordinary `&mut self` is
the entire concurrency story — no `Arc<Mutex<T>>`, no channels, no lock-ordering
bugs, and the borrow checker guards the state transitions for free.[^3] The
states are an `enum`, the effects are an `enum`, and the clock is a parameter.
Contrast the async alternative: `async fn` compiles to a state machine too, but
an implicit one welded to a runtime and required to be `'static`, which is what
forces the `Arc<Mutex<_>>`/actor machinery in the first place.[^3] Same
determinism `#![no_std]` cores exploit ([fcis-in-rust](fcis-in-rust.md)); here the environment
being excluded is sockets and time rather than all effects.

## Where it shows up

- **quinn / quinn-proto** — the production split, at `72f03d4`: the workspace
  README states the layering outright — **quinn-proto** is the "deterministic
  state machine of the protocol which performs **no** I/O internally and is
  suitable for use with custom event loops", while the **quinn** crate is the
  "high-level async API based on tokio" that "will be used by most developers" —
  that is, tokio *is* quinn's driver, the default consumer of the machine.[^4]
  The crate docs repeat it: no networking code, no OS timestamps.[^4] The API is
  the canonical vocabulary: in `quinn-proto/src/connection/mod.rs`,
  `poll_timeout`, `poll_endpoint_events`, `poll_transmit`, `handle_event`,
  `handle_timeout`; effects leave as the `Transmit` struct in
  `quinn-proto/src/lib.rs` (destination `SocketAddr`, ECN codepoints, segment
  size) for `quinn`'s socket code to execute.[^4]
- **str0m** — the shape made API, at `c574b80`: README — "This is a [Sans I/O]
  implementation meaning the `Rtc` instance itself is not doing any network
  talking. Furthermore it has no internal threads or async tasks. All operations
  are happening from the calls of the public API."[^5] In `src/lib.rs` the whole
  boundary is two enums and two verbs: `Input` = `Timeout(Instant)` \|
  `Receive(Instant, Receive)`; `Output` = `Timeout(Instant)` \|
  `Transmit(Transmit)` \| `Event(Event)`; `Rtc::handle_input` consumes the
  former, `Rtc::poll_output` produces the latter, and the doc example is
  literally the loop: wait for network data or the advertised timeout, feed it
  in.[^5] Firezone runs a slice of it (the `IceAgent` alone) inside its own
  state machine — composition without a runtime commitment.[^3]
- **sans-io-example** — one machine, two drivers, at `2ba2cbb` (unlicensed:
  describe and cite only). The workspace splits `ping-core` from its drivers:
  the core exposes `Input::{Datagram(bytes, Instant), Time(Instant)}` and
  `Output::{Event, Send, Timeout}`, advanced by a single
  `handle_input(&mut self, input, &mut impl Context)` that borrows a reusable
  buffer from the driver's `Context` trait.[^6] `ping-sync` drives it with
  `socket2` and a read timeout, mapping a would-block to `Input::Time`;
  `ping-tokio` drives the *same core* with `tokio::select!` over ctrl-c, a sleep
  (→ `Input::Time`) and an async read (→ `Input::Datagram`).[^6] The payoff
  shows in the core's tests: RTT assertions against synthetic `Instant`s,
  timeout transitions exercised without a network or a sleep.[^6]
- **awesome-sans-io** — the index, at `4164b0d` (CC0): a catalog of no-I/O
  protocol libraries whose one-line definition matches this note's TL;DR — "You
  hand it the bytes you received and the current time, and it hands back the
  bytes to send, the events that happened and the time it next needs you to call
  it" — plus the reading list (hyper-h2, quiche, gidgethub, mitmproxy) tracing
  the pattern's history across languages.[^7]

## When NOT to use it

- **It is not an application architecture.** The pattern's subject is a
  protocol/transport boundary — a machine that waits on bytes and timers.
  Structure an ordinary CLI around `handle_*`/`poll_*` verbs and you've built an
  event loop around nothing; the general-case decide/do split is
  [fcis-in-rust](fcis-in-rust.md), streaming data is [pipeline-composition-in-rust](../../../rust-patterns/references/patterns/pipeline-composition-in-rust.md).
- **One runtime, no tests to earn.** The payoffs are multi-runtime reuse,
  embedded reach, and deterministic time-travel tests. A tokio-only server
  hitting one socket has the first two and gets the third cheaply enough from
  `tokio::time` pausing. Even quinn, the flagship, tells most developers to use
  the high-level tokio-shaped crate rather than drive the machine
  themselves.[^4]
- **Sequential workflows read worse.** `async`/`await` *is* a compiler-built
  state machine, and long request/response choreography reads linearly in it;
  hand-written machines make the same flow a switch statement with fields —
  Firezone lists this tedium as a standing cost.[^3]
- **The driver is now yours, bugs included.** A `poll_timeout` that fails to
  advance busy-loops the event loop; timer scheduling, partial writes, and
  wake-up races that a runtime normally owns become your code to get right
  (named failure, Firezone).[^3]
- **Sparse supplier market.** If the protocol you need already ships as a
  batteries-included async client (reqwest and most API SDKs), there is no
  machine to reuse — the ecosystem chose color. Firezone flags the same thinness
  of the sans-I/O library shelf.[^3]

## Neighbors

- vs. **FCIS**: the same purity split, opposite control — an FCIS core is called
  by its shell and returns decided effects (push); a sans-I/O machine is driven
  by external events and answers with effects plus its next wake-up (pull). Both
  are in the corpus precisely to keep that distinction load-bearing:
  [fcis-in-rust](fcis-in-rust.md).
- vs. **hexagonal**: hexagonal ports are domain-shaped and numerous; the
  sans-I/O boundary is protocol-shaped and roughly two methods wide
  (in-bytes/time, out-effects). Same dependency-inversion spine
  ([hexagonal-in-rust](hexagonal-in-rust.md)).
- vs. **actor/single-writer**: the single-writer insight without the mailbox —
  one `&mut self` under ordinary call frames instead of a task owning state
  behind a channel; Firezone rejects `Arc<Mutex<_>>`/actor machinery for exactly
  this reason, and the actor note shows when a mailbox *is* the point
  ([actor-single-writer-in-rust](actor-single-writer-in-rust.md)).
- with **parse-don-validate**: the machine's edge is a parser — raw bytes become
  typed events (or a typed error value) at `handle_input`, and no interior
  transition ever re-inspects what the boundary already proved
  ([parse-dont-validate-in-rust](../../../rust-patterns/references/patterns/parse-dont-validate-in-rust.md)); str0m's `Result<_, RtcError>` and the ping
  core's typed `Error` enum are the shape.[^5] [^6]
- applies-to **session-core**: a command-in / revisioned-state-out core is
  driven exactly this way — the settled design applies, not re-litigated
  (`session-core-rust-architecture`).

## Related

- [parse-dont-validate-in-rust](../../../rust-patterns/references/patterns/parse-dont-validate-in-rust.md) — the bytes-to-events boundary that keeps the
  machine's interior total
- [fcis-in-rust](fcis-in-rust.md) — the push-shaped sibling; same wall, different door
- [actor-single-writer-in-rust](actor-single-writer-in-rust.md) — same single owner, mailbox included
- [command-in-rust](../../../rust-patterns/references/patterns/command-in-rust.md) — effects-as-values is the machine's return policy
- `session-core-rust-architecture` — a driven core as settled product design

## References

[^1]: Brett Cannon, *Network protocols, sans I/O* + *Writing I/O-Free (Sans-I/O)
    Protocol Implementations*, sans-io.readthedocs.io (2016) — the naming site:
    no-I/O (not abstracted-I/O), the reusability argument, the caller-drives
    rule; fetched and opened: <https://sans-io.readthedocs.io/>.

[^2]: Cory Benfield, *The New Hyper* (2015) and the PyCon US 2016 talk cited by
    the sans-io site — `hyper-h2` does no I/O and so runs under gevent, Twisted,
    or asyncio: <https://lukasa.co.uk/2015/10/The_New_Hyper/>; talk:
    <https://www.youtube.com/watch?v=7cC3_jGwl_U>.

[^3]: Thomas Eizinger, *sans-IO: The secret to effective Rust for network
    services*, Firezone blog (2024) — `handle_*`/`poll_*` vocabulary, `Transmit`
    as dependency inversion, time as `Instant` parameters, the Rust-ownership
    argument (`&mut self`, no `Arc<Mutex<_>>`, no tasks), the named downsides
    (busy-looping drivers, tedious sequential workflows, thin library shelf),
    and the quinn-proto/quiche/str0m list; fetched and opened:
    <https://www.firezone.dev/blog/sans-io>.

[^4]: quinn-rs, *quinn* (MIT OR Apache-2.0) — `README.md` Overview (quinn-proto
    "performs **no** I/O internally"; quinn "will be used by most developers"),
    `quinn-proto/src/lib.rs` crate docs and `Transmit`,
    `quinn-proto/src/connection/mod.rs` (`poll_timeout`, `poll_endpoint_events`,
    `poll_transmit`, `handle_event`, `handle_timeout`) at commit `72f03d4`,
    cited and opened: <https://github.com/quinn-rs/quinn>.

[^5]: algesten, *str0m* (MIT OR Apache-2.0) — `README.md` ("no internal threads
    or async tasks"), `src/lib.rs` (`Input`, `Output`, `Rtc::handle_input`,
    `Rtc::poll_output`, the doc-example loop) at commit `c574b80`, cited and
    opened: <https://github.com/algesten/str0m>.

[^6]: k0nserv, *sans-io-example* — **no license (all rights reserved)**;
    structure described only, zero code copied: `README.md`,
    `ping-core/src/lib.rs` (`Input`/`Output`/`Context`, synthetic-`Instant`
    tests), `ping-sync/src/main.rs`, `ping-tokio/src/main.rs` at commit
    `2ba2cbb`: <https://github.com/k0nserv/sans-io-example>.

[^7]: FalkWoldmann, *awesome-sans-io* (CC0) — definition paragraph and Reading
    list in `readme.md` at commit `4164b0d`, cited and opened:
    <https://github.com/FalkWoldmann/awesome-sans-io>.
