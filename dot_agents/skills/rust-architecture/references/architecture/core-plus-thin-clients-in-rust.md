<!-- Vendored from the pkm vault: notes/core-plus-thin-clients-in-rust.md (vault 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note, never this copy. -->

# Core with thin clients — not a peer architecture but the topology the others live inside; the one real Rust decision is whether the core's face is a library API or a versioned protocol

> TL;DR: many faces, one stateful truth — CLI, TUI, GUI, and agent clients
> render input and translate output while every state transition goes through
> one core; the design has no founding paper (the 2020s evidence wave — jj,
> helix, codex, ACP, Crux — is the spec), and its whole cost/benefit in Rust
> collapses to one question: is the core's interface a crate others link, or a
> protocol others speak?

## The design (origin)

No single inventor. The recognizable ancestors: Cockburn already allowed
multiple *driving* adapters on one application (this note is what happens when
those adapters become separate processes or binaries), and Fowler's
presentation/domain/data-source trio prescribed a thin presentation layer over a
domain that owns the rules.[^1] The modern Rust lineage is explicit about "one
core, many faces": Crux ships it as a slogan — **shared core for behavior, thin
shell for UI** — compiled to iOS, Android, and WebAssembly from one Rust
core.[^2] The agent era generalized it again: the **Agent Client Protocol**
exists precisely so any editor client can drive any agent core across a process
boundary.[^3]

```text
      clients (thin: render + translate, no authoritative state)
   ┌─────────┐   ┌─────────┐   ┌─────────┐   ┌─────────┐
   │   CLI   │   │   TUI   │   │   GUI   │   │  agent  │
   └────┬────┘   └────┬────┘   └────┬────┘   └────┬────┘
        │   library API  ─ or ─  versioned wire protocol   │
        ▼             ▼           ▼             ▼
   ┌──────────────────────────────────────────────────────┐
   │                        core                          │
   │  state machine · commands in · revisioned state out  │
   │  (inside it: FCIS, actors, pipes — the other notes)  │
   └──────────────────────────────────────────────────────┘
```

The vault already settled the internal design of the hard instance of this
topology — a session core serving GUI/CLI/agent clients as equal peers: **single
writer, commands in / revisioned state out, the core never waits on a client** —
see `session-core-rust-architecture`. This note applies that result and maps
where the shape shows up; it does not re-litigate it.

## The dependency rule

Clients depend only on the core's public interface; the core depends on no
client and exposes no client types. Enforcement comes in two grades, and this
*is* the design decision:

- **In-process (library API).** The core is a crate; each client is a binary
  that depends on it; the workspace dependency graph is the enforcement —
  mechanically checkable, zero serialization, but every client links the core
  and shares its lifetime and thread.
- **Out-of-process (protocol).** The core runs as a server speaking a versioned
  wire protocol; enforcement is physics — a client *cannot* reach the state even
  if it wants to — and you get crash isolation and cross-language clients. You
  pay: transport, framing, versioning, reconnection/attach semantics
  (`daemon-attach-or-start-handshake`), and pushed-event wakeups for UIs
  (`rust-gui-framework-tradeoffs`).

A client is "thin" iff it holds no business decisions and no authoritative
state; the moment a client caches *rules* (not rendering), the topology has
quietly become replication, with all of that word's problems.

## The Rust Shape

The interface is a trait (in-process) or a protocol crate (out-of-process); the
core is a single-writer state machine whose API takes commands and hands back
revisioned snapshots — the session-core contract in miniature:

```rust,warn
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Qc {
    pub kept: usize,
    pub dropped: usize,
}

#[derive(Debug)]
pub enum Command {
    Ingest { mean_quality: f64, len: usize },
}

#[derive(Debug, PartialEq)]
pub struct Snapshot {
    pub revision: u64,
    pub qc: Qc,
}

#[derive(Default)]
pub struct Core {
    revision: u64,
    qc: Qc,
}

impl Core {
    // Commands in: every mutation is one serial entry point returning the
    // revision it produced.
    pub fn apply(&mut self, command: Command) -> u64 {
        match command {
            Command::Ingest { mean_quality, len } => {
                if len > 0 && mean_quality >= 20.0 {
                    self.qc.kept += 1;
                } else {
                    self.qc.dropped += 1;
                }
            }
        }
        self.revision += 1;
        self.revision
    }

    // Revisioned state out: clients render snapshots, never fields.
    pub fn snapshot(&self) -> Snapshot {
        Snapshot { revision: self.revision, qc: self.qc }
    }
}

// Two clients sharing one core through one API. Neither can reach `qc`
// directly, so neither can fork the truth: what differs is only presentation.
fn cli_summary(core: &mut Core) -> String {
    let snap = core.snapshot();
    format!("rev {} — kept {}, dropped {}", snap.revision, snap.qc.kept, snap.qc.dropped)
}

fn gui_badge(core: &mut Core) -> String {
    core.snapshot().qc.kept.to_string()
}

fn main() {
    let mut core = Core::default();
    core.apply(Command::Ingest { mean_quality: 35.0, len: 5 });
    core.apply(Command::Ingest { mean_quality: 10.0, len: 5 });
    assert_eq!(cli_summary(&mut core), "rev 2 — kept 1, dropped 1");
    assert_eq!(gui_badge(&mut core), "1");
    assert_eq!(core.snapshot().revision, 2);
}
```

Why this shape: Rust links libraries at compile time, so the in-process grade is
nearly free and *type-checked across the boundary* — which is why the Rust
ecosystem's first answer to "many clients" is "more binaries, one core crate"
(jj, helix). The protocol grade appears when clients must cross a process or
language line, and then it appears hard: codex's TUI no longer names
`codex-core` at all, only `app-server-client` and the protocol crate.[^4] Crux
pushes the same split across *languages* — the core's
`Event/Model/ViewModel/Effect` interface is type-generated to Swift, Kotlin, and
TypeScript, and the WebAssembly target *forces* the core side-effect-free
because the sandbox has nothing to be impure with.[^2] For the in-process
mechanism of a state-owning core (one task, messages in) see
[actor-single-writer-in-rust](actor-single-writer-in-rust.md).

## Where it shows up

- **jj** at `4aa458e` (Apache-2.0) — library-grade topology in a workspace:
  `core/` (`jj-core`, "core types and algorithms"), `lib/` (`jj-lib`, the public
  library that `pub use`s `jj_core` items), `frontend/` ("helpers for building
  user interfaces"), and `cli/` on top; the CLI is a face, and the engine is
  consumable without it.[^5]
- **helix** at `ffcec2e` — the same split with an explicit seam for future
  faces: workspace members include `helix-core` ("core editing primitives"),
  `helix-view` ("UI abstractions for use in backends") and `helix-term` (the
  terminal frontend); the editor's behavior lives below a layer whose stated job
  is to be re-backed by another frontend.[^6]
- **codex** at `cfbdbdc` (Apache-2.0) — the drift from library to protocol,
  visible in two Cargo manifests: `codex-rs/tui/Cargo.toml` depends on
  `codex-app-server-client`/`-daemon`/`-protocol` and **not** on `codex-core`,
  while `codex-rs/exec/Cargo.toml` still links `codex-core` directly — a live
  transitional state; `codex-rs/app-server/README.md` documents the
  client-facing protocol, including replaying pending approval prompts to a
  *reconnecting* client.[^4]
- **agentclientprotocol/rust-sdk** at `6356767` — the topology standardized:
  crates for building clients, agents, and proxies over one protocol, so an
  agent core gains editor clients it has never seen.[^3]
- **crux** at `158a3a6` — `crux_core/src/lib.rs`: the `App` trait
  (`Event`/`Model`/`ViewModel`/`Effect`, `update` returning a `Command` of
  managed effects) is the core's whole face; shells subscribe to view models and
  execute effects.[^2]
- **clean-architecture-with-rust** at `3a2f2ba` (unlicensed — describe only) —
  one domain/application core with four separate client faces: three
  workspace-member binaries (`crates/cli`, `crates/desktop-egui`,
  `crates/web-server-warp`) plus `crates/web-app`, a wasm/Trunk crate the root
  workspace deliberately excludes (`exclude`, root `Cargo.toml`).[^7]

## When NOT to use it

- **One client, one process, foreseeable future.** Then the topology is just
  "have a library" — the extra crate boundary yes, the protocol no, the daemon
  never. Premature daemonization buys you an attach handshake, a versioning
  policy, and an event-delivery wake-up problem before your first feature
  (`daemon-attach-or-start-handshake`).
- **Stateless tools.** A converter or pipeline has no shared mutable truth to
  protect; pipes-and-filters or FCIS alone suffice
  ([pipes-and-filters-in-rust](pipes-and-filters-in-rust.md), [fcis-in-rust](fcis-in-rust.md)).
- **Clients that need local interaction state anyway.** Drag selections, scroll
  positions, animation — putting those in the core makes every keystroke a round
  trip; keeping them in the client is fine *because they are not authoritative*.
  The judgment ("what does this input *mean*") is what must cross the boundary;
  the texture should not.
- **Cost of the protocol grade, stated plainly:** every interface becomes a
  compatibility surface (semver on messages), every call a serialization, and
  debugging spans two processes. Codex carries app-server-protocol versioning
  machinery as permanent overhead.[^4]

## Neighbors

- This is the **container**, not a peer: inside the core sit FCIS
  ([fcis-in-rust](fcis-in-rust.md)), the single-writer actor mechanism
  ([actor-single-writer-in-rust](actor-single-writer-in-rust.md)), pipes for dataflow
  ([pipes-and-filters-in-rust](pipes-and-filters-in-rust.md)); the client face for GUIs meets TEA
  ([elm-architecture-in-rust](elm-architecture-in-rust.md)) and the framework choice
  (`rust-gui-framework-tradeoffs`).
- vs. **plugin/microkernel**: there the outer pieces *extend* the core and are
  discovered at runtime; here they *face* it and are known at build
  ([plugin-microkernel-in-rust](plugin-microkernel-in-rust.md)).
- vs. **hexagonal**: ports/adapters draw one application with swappable edges;
  core+clients assumes several *driving* edges may live in different processes,
  which is where the protocol grade comes from ([hexagonal-in-rust](hexagonal-in-rust.md)).

## Related

- `session-core-rust-architecture` — the settled internal design this topology
  wraps (single writer, commands in / revisioned state out)
- `daemon-attach-or-start-handshake` — the price ticket of the protocol grade
- `rust-gui-framework-tradeoffs` — how pushed events wake a client UI
- [actor-single-writer-in-rust](actor-single-writer-in-rust.md) — the mechanism enforcing "one writer"
- [plugin-microkernel-in-rust](plugin-microkernel-in-rust.md) — extension vs. facing

## References

[^1]: Alistair Cockburn, *Hexagonal Architecture* (multiple driving adapters):
    <https://alistair.cockburn.us/hexagonal-architecture/>; Martin Fowler,
    *Presentation Domain Data Layering* (bliki, 2006 series) —
    presentation/domain/data-source separation, "multiple presentations on top
    of the same domain logic":
    <https://martinfowler.com/bliki/PresentationDomainDataLayering.html>.

[^2]: redbadger, *crux* (Apache-2.0) — README "Shared Core for Behavior / Thin
    Shell for UI", Wasm-sandbox argument; `crux_core/src/lib.rs` `App` trait at
    commit `158a3a6`, opened: <https://github.com/redbadger/crux>; book:
    <https://redbadger.github.io/crux>.

[^3]: agentclientprotocol, *rust-sdk* (Apache-2.0) — README: protocol
    standardizing editor↔agent communication; client/agent/proxy crates at
    commit `6356767`, opened: <https://github.com/agentclientprotocol/rust-sdk>;
    spec site: <https://agentclientprotocol.com/>.

[^4]: openai, *codex* (Apache-2.0) — `codex-rs/tui/Cargo.toml` (app-server
    client/daemon/protocol deps, no codex-core), `codex-rs/exec/Cargo.toml`
    (direct codex-core dep), `codex-rs/app-server/README.md` (approval replay on
    reconnect) at commit `cfbdbdc`, opened: <https://github.com/openai/codex>.

[^5]: jj-vcs, *jj* (Apache-2.0) — workspace `members` and crate descriptions
    (`core/Cargo.toml`, `frontend/Cargo.toml`, `lib/Cargo.toml`),
    `lib/src/lib.rs` `pub use jj_core::…`, `cli/Cargo.toml` deps at commit
    `4aa458e`, opened: <https://github.com/jj-vcs/jj>.

[^6]: helix-editor, *helix* (MPL-2.0 — structure cited only, no code adapted) —
    `helix-core/Cargo.toml`, `helix-view/Cargo.toml`, `helix-term/Cargo.toml`
    descriptions at commit `ffcec2e`, opened:
    <https://github.com/helix-editor/helix>.

[^7]: flosse, *clean-architecture-with-rust* — **no license (all rights
    reserved)**; structure paraphrased only, client crate names from the
    workspace at commit `3a2f2ba`:
    <https://github.com/flosse/clean-architecture-with-rust>.
