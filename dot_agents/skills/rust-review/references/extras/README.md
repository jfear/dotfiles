# extras/ — gap-fill notes

Notes for topics the `../idioms/` corpus does not cover: async tasks,
channels, low-level concurrency, performance and memory habits, numeric
correctness, serde wire formats, tracing-based observability, unsafe
deep-dives (MaybeUninit, Miri, the Rust 2024 FFI boundary, manual
`Send`/`Sync`), rustdoc contracts, naming, lint policy, and Cargo
project structure. Adapted from
[leonardomso/rust-skills](https://github.com/leonardomso/rust-skills)
(commit `0e94a9e`, MIT); rule bodies rewritten, not copied.

## How to use

Same as the idioms notes: read the whole note before applying it — the
Use when / avoid when section, not the TL;DR, decides applicability.

## License

See [LICENSE-notes.md](LICENSE-notes.md); each note cites its upstream rule id.
