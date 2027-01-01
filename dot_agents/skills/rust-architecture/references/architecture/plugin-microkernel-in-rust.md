<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/plugin-microkernel-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Plugin / microkernel in Rust — the kernel is a dispatcher and the whole design is the boundary: nushell draws it around a child process, extism inside the process at the wasm sandbox; a trait-object registry is the same shape with no boundary, which is honest but is not a plugin system

> TL;DR: the microkernel (POSA 1, 1996) keeps a minimal core and treats
> everything else as extensions plugged into a socket the core defines; in Rust
> you build that socket three ways and the only real decision is where foreign
> code runs — `Vec<Box<dyn Trait>>` (in-process, no isolation, zero ceremony;
> this is dependency injection, not a plugin system), child-process plugins
> (nushell: serialized protocol over stdio, crash isolation, any language, and a
> process lifecycle that becomes your bug), or embedded wasm (extism: untrusted
> code in your own process under memory isolation, capabilities only through
> host functions you hand out). The brand adds nothing above that boundary
> decision — the protocol *is* the architecture.

## The design (origin)

The pattern is one of the oldest named in the literature: the **Microkernel**
pattern of Pattern-Oriented Software Architecture Volume 1 (Buschmann, Meunier,
Rohnfeld, Sommerlad, Stal, 1996) — "separates a minimal functional core from
extended functionality and customer-specific parts. The microkernel also serves
as a socket for plugging in these extensions and coordinating their
collaboration" — prescribed for systems that must adapt to changing
requirements.[^1] The everyday word is younger and looser: a *plug-in system*
lets "your users … add some logic into certain points in your application. You
decide where this logic runs, and your users decide what the plug-in does"
(Extism's framing), aimed at the feature request the core team will never get
to.[^2]

```text
    ┌──────────────────────────────────────────────────────────────────────────────┐
    │ kernel: minimal core + socket for extensions                                 │
    │ core logic │ extension contract │ dispatch                                   │
    └────────┬────────────────────────┬────────────────────────┬──────────────────┘
             │                        │                        │
     no boundary             process boundary          wasm boundary
             │                        │                        │
  Box<dyn Trait>          child executable,         .wasm module:
  registry, all           serialized proto-         bytes in / bytes
  linked at build:        col over stdio:           out across an
  plain poly-             crash isolation,          isolated memory
  morphism (DI)           any language —            region; host func-
                          the lifecycle is          tions are the
                          yours to manage           only capability
```

The two Rust systems that make this a real decision rather than an abstraction
are both load-bearing products: nushell's plugin API, and the Extism framework.
They agree on everything except the boundary, so this note is written as their
comparison.

## The dependency rule

Direction, first and boring: **extensions depend on the kernel's contract; the
kernel depends on no extension, ever — not even by name.** The kernel knows
signatures (nushell) or function names and byte buffers (extism); the concrete
plugin type never appears in a kernel type signature. In Cargo terms the rule is
mechanically checkable, like every dependency arrow in this corpus: nushell's
engine crates build against `nu-plugin-protocol` and never against any
`nu_plugin_*` crate; plugins build against `nu-plugin`. A plugin added to the
registry changes zero files in the core — and that is the falsifiable test that
separates this architecture from plain polymorphism: if adding a capability
means recompiling the core, you built a strategy pattern, not a plug-in system.

The second rule is the one the older POSA formulation doesn't contain and the
modern systems put first: **whatever crosses the boundary must be serializable
data, and the boundary is a trust boundary.** Nushell's plugin receives an
`EvaluatedCall` and a `Value` — deserialized copies of the call and input, not
live engine data; its only engine power is the explicit `EngineInterface`
callback handle[^3]; Extism plugins exchange only byte buffers with an isolated
memory region "from both host and plugin"[^4] and can reach the outside world
only through host functions the host explicitly links; the core ABI has no
disk/filesystem access — deliberately withheld — although a host may opt into
mounting directories for a WASI plugin via the manifest's `allowed_paths`.[^4]
[^5] The kernel's dispatcher must treat every message from an extension as an
untrusted parse target, which is why the shape of it is a strict enum: an
unknown variant is a typed rejection, not a panic (see the snippet;
[parse-dont-validate-in-rust](../../../rust-patterns/references/patterns/parse-dont-validate-in-rust.md)).

## The Rust Shape

The running example fits: a FASTQ QC plugin, added to a tool whose core was
never recompiled for it.

```rust,warn
// The irreducible microkernel: the kernel knows no concrete plugin — it
// dispatches by name over messages *it* defines. Replace the in-process
// dispatch loop with a pipe and message-pack and this is nushell's
// protocol; replace the Box<dyn Plugin> with a wasm module handle and
// it is extism's. The contract is the same; the boundary is the choice.
use std::collections::HashMap;

#[derive(Debug, PartialEq)]
enum Request {
    Signatures,
    Call { name: String, input: String },
}

#[derive(Debug, PartialEq)]
enum Reply {
    Signatures(Vec<String>),
    Ok(String),
    NoSuchCommand(String),
    PluginFailed(String),
}

/// The SDK surface: everything a plugin author must implement.
trait Plugin {
    fn name(&self) -> &str;
    fn run(&self, input: &str) -> Result<String, String>;
}

struct Kernel {
    plugins: HashMap<String, Box<dyn Plugin>>,
}

impl Kernel {
    fn new() -> Kernel {
        Kernel { plugins: HashMap::new() }
    }

    fn register(&mut self, plugin: Box<dyn Plugin>) {
        self.plugins.insert(plugin.name().to_string(), plugin);
    }

    fn dispatch(&self, request: Request) -> Reply {
        match request {
            Request::Signatures => {
                let mut names: Vec<String> = self.plugins.keys().cloned().collect();
                names.sort();
                Reply::Signatures(names)
            }
            Request::Call { name, input } => match self.plugins.get(&name) {
                None => Reply::NoSuchCommand(name),
                Some(plugin) => match plugin.run(&input) {
                    Ok(output) => Reply::Ok(output),
                    // A plugin's failure is data, not the kernel's problem.
                    Err(err) => Reply::PluginFailed(err),
                },
            },
        }
    }
}

/// The user-supplied extension: FASTQ read count. It knows the kernel's
/// message types and nothing else about the tool it lives in.
struct FastqReadCount;

impl Plugin for FastqReadCount {
    fn name(&self) -> &str {
        "count-reads"
    }

    fn run(&self, fastq: &str) -> Result<String, String> {
        let lines = fastq.lines().count();
        if lines % 4 != 0 {
            return Err(format!("not FASTQ: {lines} lines, not a multiple of 4"));
        }
        Ok((lines / 4).to_string())
    }
}

fn main() {
    let mut kernel = Kernel::new();
    kernel.register(Box::new(FastqReadCount));

    match kernel.dispatch(Request::Signatures) {
        Reply::Signatures(names) => assert_eq!(names, vec!["count-reads".to_string()]),
        other => panic!("expected signatures, got {other:?}"),
    }
    match kernel.dispatch(Request::Call {
        name: "count-reads".into(),
        input: "@read1\nACGT\n+\nIIII\n".into(),
    }) {
        Reply::Ok(count) => assert_eq!(count, "1"),
        other => panic!("expected ok, got {other:?}"),
    }
    match kernel.dispatch(Request::Call {
        name: "count-reads".into(),
        input: "junk".into(),
    }) {
        Reply::PluginFailed(err) => assert!(err.contains("multiple of 4")),
        other => panic!("expected failure reply, got {other:?}"),
    }
    // An unknown command is a typed rejection, never a panic: the
    // dispatcher's match has no catch-all to hide a wire mistake in.
    match kernel.dispatch(Request::Call { name: "nope".into(), input: String::new() }) {
        Reply::NoSuchCommand(name) => assert_eq!(name, "nope"),
        other => panic!("expected unknown-command reply, got {other:?}"),
    }
}
```

Why Rust takes this shape: `Box<dyn Trait>` is the in-process socket — a vtable
is exactly "a socket for plugging extensions into", so the microkernel's
structure costs nothing inside one program and the question becomes purely where
the vtable stops being enough. It stops being enough when plugin and kernel must
not share a failure domain (a plugin segfault must not take the shell), must not
share a trust domain (untrusted code), or must not share a build (a Python
plugin against a Rust host). At that point the trait method call becomes a
message: Rust enums serialize to a tagged wire format with `serde` unchanged,
which is precisely nushell's `PluginCall`/`PluginInput` enums over
MessagePack,[^3] and the same reason extism's entire ABI can be
`(name, bytes) -> bytes`.[^5] The third theoretical option — loading a Rust
dylib and calling it in-process — is the one the ecosystem mostly declines: Rust
has no stable ABI, so a dylib plugin must speak a C interface at its edge anyway
or be welded to one compiler version (my inference from Rust's ABI policy, not
from the cited repos).

## Where it shows up

- **nushell** — the process-boundary answer, at `d747907`. A plugin is a
  separate executable: the contributor book states the shape — "Plugins are
  executable applications that communicate with Nu by exchanging serialized data
  over a stream (much in the same way VSCode plugins do)", stdio or a local
  socket, in two stages: signature exchange, then calls.[^6] In the tree:
  `crates/nu-plugin-protocol/src/lib.rs` is the wire format —
  `PluginInput::Hello` "must be the first message", `Call(id, PluginCall)` where
  `PluginCall` is `Metadata | Signature | Run | GetCompletion | CustomValueOp`,
  `Goodbye` = "exit after all currently executing plugin calls are finished",
  plus stream flow-control (`Data/End/Drop/Ack`) and `Signal(SignalAction)` to
  relay Ctrl-C into the child.[^3] The plugin side implements two traits:
  `Plugin` (`crates/nu-plugin/src/plugin/mod.rs` — `version()`, `commands()`;
  commands are fixed at serve time, "not possible to change the defined commands
  during runtime") and `PluginCommand` (`plugin/command.rs` — `name`,
  `signature`, `run`), and `main` is one call:
  `serve_plugin(&MyPlugin, MsgPackSerializer)` (`plugin/mod.rs`), which refuses
  to run at all without `--stdio`/`--local-socket`: "This plugin must be run
  from within Nushell."[^3] The kernel side keeps a registry file
  (`$nu.plugin-path`, filled by `plugin add`, loaded at startup —
  `crates/nu-cmd-plugin/src/commands/plugin/`: add, list, rm, stop, use), spawns
  children, keeps them **persistent** across calls, and stops idle ones with a
  per-plugin GC thread (`crates/nu-plugin-engine/src/gc.rs`).[^6] The lifecycle
  is explicitly cooperative, not a kill: the engine sends `Goodbye`
  (`nu-plugin-engine/src/interface/mod.rs`) and on stop "we don't try to kill
  the process or anything, we just drop the RunningPlugin. It should exit soon
  after" (`nu-plugin-engine/src/persistent.rs`) — a stdio plugin also exits when
  stdin closes: the message reader maps `ErrorKind::UnexpectedEof` to
  end-of-stream (`crates/nu-plugin-core/src/serializers/msgpack.rs`), the serve
  loop ends, and the process returns normally. That "should" is exactly the gap
  `child-process-kill-semantics` exists for: a plugin you merely drop may
  linger; only `kill(-pgid, SIGTERM)` → grace → `SIGKILL` guarantees the tree is
  gone. Nushell's own answer to hard interruption is the `Signal` relay —
  cooperation again, down to the plugin's choice of whether to act on it.
- **nu_plugin_bio** — a real third-party plugin at `49ab341` (MIT):
  `impl Plugin for BioPlugin` lists 21 `SimplePluginCommand`s, among them
  `from fastq`, whose `signature` declares
  `input_output_type(Type::Binary, Type::Table)` and whose `run` is three lines
  delegating to `noodles` FASTQ parsing (`src/nu/mod.rs`).[^7] This is the
  corpus's running example shipped as a plugin: FASTQ bytes in, nushell table
  out, in a crate that nushell has never heard of and never links — the
  dependency rule as published reality.
- **extism** — the wasm-boundary answer, at `1a5bde1`. Host side: declare a
  `Manifest` (plugin code from disk/network/embed, `timeout_ms`,
  `MemoryOptions { max_pages, max_http_response_bytes, max_var_bytes }` —
  `manifest/src/lib.rs`), then call any exported function by name with bytes:
  `Plugin::call(name, input)` (`runtime/src/plugin.rs`).[^4] The isolation is a
  tiny piece of the runtime itself: `kernel/src/lib.rs` documents the "Extism
  kernel" as "isolated memory from both host and plugin — an allocator for
  managing that memory — input/output handling — error message handling"; host
  and plugin exchange offsets into that one region and nothing else.[^4] The
  announcement post states the bet: "This makes it safe to execute untrusted,
  3rd party plug-in code even while it's directly embedded within the same OS
  process as your program", with capabilities imported as host functions (HTTP,
  vars, config) and direct filesystem access deliberately left out.[^5] Same
  socket as nushell — name + bytes — no process, no kill semantics, but every
  capability the plugin needs must be modeled and handed across.

## When NOT to use it

- **No external code arrives at runtime → you don't have a plugin system.** If
  every "extension" is a trait object you compiled yourself, the honest design
  is the strategy pattern / DI, and the plugin vocabulary is marketing. The
  boundary earns its serialization tax only for code you do not compile, do not
  trust, or do not release with.
- **The process boundary costs a lifecycle, and the lifecycle is the bugs.**
  Every value crosses a serializer; closures handed to plugins "can only refer
  to values that would be valid to send"[^6]; engine and plugin versions drift
  (nushell's `version()` handshake and the "may be incompatible with the version
  of nushell" error exist because of it); and stopping a plugin is cooperative
  "should exit soon"[^3] — the guarantee-grade teardown is the kill ladder of
  `child-process-kill-semantics`, which nushell pointedly does not run.
- **The wasm boundary costs a capability budget.** A plugin can't touch the OS,
  threads, or files unless you model host functions for it; extism gives a
  plugin no filesystem unless the host opts into a WASI directory mount
  (`allowed_paths`).[^4] If your extensions need the machine (GPU, subprocesses,
  big memory), process plugins or a daemon are the better perimeter.
- **For one user's own extensibility, cheaper answers usually win.** A config
  file, a filter expression language, or (for a shell-like tool) the host's own
  scripting beats a plugin ABI: nushell has all three alongside plugins
  precisely because most "I wish the tool could…" requests don't need a new
  process.
- **Sparse middle ground in Rust.** Between trait objects and these two
  frameworks there is little shipped: dynamic Rust dylibs are ABI-fragile (see
  §The Rust Shape, inference), so the decision snaps to one of the poles faster
  than in GC ecosystems with `dlopen` plugin traditions.

## Neighbors

- vs. **hexagonal**: ports and adapters are the same direction rule inside one
  trusted process; the plugin boundary is what you get when the adapter arrives
  after release and may be hostile — same arrow, added process or sandbox, and a
  protocol instead of a trait ([hexagonal-in-rust](hexagonal-in-rust.md)).
- shares-the-kernel with **core + thin clients**: one core, many peripheries —
  but a thin client *drives* the core from outside, while a plugin *runs inside*
  the core's turn as a called extension; if your "plugins" start initiating
  work, they are clients and you need the topology note instead
  ([core-plus-thin-clients-in-rust](core-plus-thin-clients-in-rust.md)).
- with **FCIS**: the kernel's dispatch is a pure decide-then-do loop over
  values, and the wire enums are parse-don't-validate at the edge: raw bytes
  become typed messages or a typed error, never re-inspected downstream
  ([fcis-in-rust](fcis-in-rust.md), [parse-dont-validate-in-rust](../../../rust-patterns/references/patterns/parse-dont-validate-in-rust.md)).
- with **command**: every `Call` is a command value — named intent, carried
  data, serializable, replayable in principle ([command-in-rust](../../../rust-patterns/references/patterns/command-in-rust.md)).
- vs. **actor/single-writer**: a persistent nushell plugin *is* an actor (one
  process, messages in), but the plugin pattern is about *who may add code*, the
  actor pattern about *who owns state* — different axes, they compose
  ([actor-single-writer-in-rust](actor-single-writer-in-rust.md)).

## Related

- `child-process-kill-semantics` — what "the plugin should exit soon" is
  worth, and the ladder that makes it worth more
- [hexagonal-in-rust](hexagonal-in-rust.md) — the same dependency arrow without a trust boundary
- [core-plus-thin-clients-in-rust](core-plus-thin-clients-in-rust.md) — the other one-core-many-parts topology
- [parse-dont-validate-in-rust](../../../rust-patterns/references/patterns/parse-dont-validate-in-rust.md) — the dispatcher's wire-enum discipline
- [sans-io-in-rust](sans-io-in-rust.md) — a protocol machine is the other thing you embed; it
  shares the bytes-and-values crossing, keeps neither process nor sandbox

## References

[^1]: Frank Buschmann, Regine Meunier, Hans Rohnfeld, Peter Sommerlad, Michael
    Stal, *Pattern-Oriented Software Architecture, Volume 1: A System of
    Patterns* (Wiley, 1996), Microkernel architectural pattern, pp. 171–192 —
    "separates a minimal functional core from extended functionality and
    customer-specific parts. The microkernel also serves as a socket for
    plugging in these extensions and coordinating their collaboration"; pattern
    summary checked via the publisher-indexed description:
    <http://software-pattern.org/Book/30>.

[^2]: Extism, *Overview* — "A plug-in system is software that enables *your*
    users or customers to add some logic into certain points in your
    application. You decide where this logic runs, and your users decide what
    the plug-in does"; fetched and opened: <https://extism.org/docs/overview/>.

[^3]: nushell (MIT) at commit `d747907`, cited and opened:
    `crates/nu-plugin-protocol/src/lib.rs` (`PluginInput::Hello` first-message
    rule, `PluginCall` variants, `Goodbye`, stream flow-control, `Signal`),
    `crates/nu-plugin/src/plugin/mod.rs` (`Plugin` trait, `serve_plugin`, the
    `--stdio`/`--local-socket` handshake and "must be run from within Nushell"
    refusal), `crates/nu-plugin/src/plugin/command.rs` (`PluginCommand`,
    `SimplePluginCommand`), `crates/nu-plugin/src/plugin/interface/mod.rs`
    (`EngineInterface`), `crates/nu-plugin-core/src/serializers/msgpack.rs`
    (`UnexpectedEof` → end-of-stream),
    `crates/nu-plugin-engine/src/interface/mod.rs` (engine-side `Goodbye`),
    `crates/nu-plugin-engine/src/persistent.rs` ("We don't try to kill the
    process … It should exit soon after"), `crates/nu-plugin-engine/src/gc.rs`
    (idle-plugin GC thread), `crates/nu-cmd-plugin/src/commands/plugin/`
    (add/list/rm/stop/use). <https://github.com/nushell/nushell>.

[^4]: extism (BSD-3-Clause) at commit `1a5bde1`, cited and opened:
    `manifest/src/lib.rs` (`MemoryOptions`: `max_pages`,
    `max_http_response_bytes`, `max_var_bytes`; `timeout_ms`; `allowed_paths`
    opt-in WASI mounts), `runtime/src/plugin.rs` (`Plugin`, `Plugin::call`),
    `kernel/src/lib.rs` (Extism kernel docs: isolated memory, allocator,
    input/output, error handling). <https://github.com/extism/extism>.

[^5]: Extism, *Extism: make all software extensible* (announcement post) —
    untrusted third-party plug-in code "even while it's directly embedded within
    the same OS process", WebAssembly sandbox framing, host functions and PDKs,
    and the deliberate withholding of direct disk/filesystem access; fetched and
    opened: <https://extism.org/blog/announcing-extism>.

[^6]: Nushell contributors, *Plugins*, Nushell contributor book — plugin =
    executable exchanging serialized data over stdio or local socket ("much in
    the same way VSCode plugins do"), two-stage protocol, plugin registry file
    at `$nu.plugin-path` with `plugin add`/`plugin use`, stdio reserved for the
    protocol, closure-value restrictions, custom values as MessagePack; fetched
    and opened: <https://www.nushell.sh/contributor-book/plugins.html>.

[^7]: Max Brown, *nu_plugin_bio* (MIT) at commit `49ab341`, cited and opened:
    `Cargo.toml` (nushell 0.104 plugin, noodles backend), `src/nu/mod.rs`
    (`impl Plugin for BioPlugin`, 21-command list, `from fastq` signature and
    three-line `run`). <https://github.com/euphrasiologist/nu_plugin_bio>.
