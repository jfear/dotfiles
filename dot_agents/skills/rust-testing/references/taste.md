# Personal testing policy

The owner's bar, applied on every rust-testing run. Idiom notes cited here
resolve under `../../rust-review/references/idioms/`.

- Always red/green TDD: no implementation without a test seen failing
  first. The reviewer verifies the red-run evidence exists — the recorded
  failure line, quoted in the commit message body.
- Anti-cheat: the test file is byte-identical between the red and green
  runs. The only exception is an explicitly stated spec change, and that
  gets its own red/green cycle with the reason. Editing a test to make it
  pass is a BLOCK finding.
- Integration/e2e over unit tests when possible; unit tests are the last
  resort for dense pure logic integration cannot reach cheaply.
- Test only OUR functionality, never third-party behaviour: assert our
  types serialise to our agreed shape, never that serde works.
- cargo-mutants on core domain logic; a surviving mutant in core = a
  missing assertion (or a written note proving it equivalent).
- Error assertions match the variant —
  `matches!(err, Error::NotFound { .. })` — never just `is_err()`.
- No sleep or timing races; deterministic termination — await every join
  handle, poll with a timeout instead of sleeping.
- One behaviour per test; names read as specifications
  (`what_happens_when...` / `domain_condition_expectation`).
- Tests are the sanctioned `unwrap()` zone (`unwrap-in-tiny-scopes.md`);
  production code inherits no part of that licence.
