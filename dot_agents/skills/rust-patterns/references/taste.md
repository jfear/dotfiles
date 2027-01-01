# Personal pattern-selection policy

Owner's pattern bar; citations are corpus notes under `patterns/` or rust-review idiom slugs.

- Default: NO named pattern — use the language feature that carries the
  intent; keep the pattern name for prose (skip-gof-patterns-rust-features-cover).
- Newtype key values: ids, amounts, emails become one-field tuple
  structs at zero runtime cost (newtype-in-rust).
- Typestate where state transitions are part of the domain: make
  out-of-protocol calls fail to compile, not at runtime (typestate-in-rust).
- Parse, don't validate at boundaries: parse into the checked type —
  FromStr, serde, smart constructor (parse-dont-validate-in-rust).
- Builder only for >=3 construction parameters, most optional, or any
  required invariant — Rust's answer to named args; the exact bar is
  owner-preference (builder-in-rust).
- Avoid singleton / global state as architecture: inject the value;
  OnceLock only as the last-resort mechanism (singleton-in-rust).
- Enum over class hierarchies: closed choices live in the type system;
  dyn only for genuinely open sets (prefer-enum-state-machines-over-state-objects).
