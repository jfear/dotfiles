<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/prefer-small-single-purpose-crates.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Prefer small single-purpose crates, weighing the dependency-hell cost

> TL;DR: publish each reusable thing as its own small crate — cargo makes adding
> one cheap and the crate is the unit of reuse, compilation, and versioning —
> but keep app-private glue in `mod`s, and weigh the cost: two versions of the
> same crate are two incompatible types.

## Use when / avoid when

Use a small crate when:

- You are copying a helper into a second project: crates are how code is re-used
  between projects — the `url` crate was grown inside the Servo browser engine
  and found wide use outside it.
- Build time matters: the crate is the compilation unit, so splitting a project
  into focused crates lets more of the code build in parallel.
- You want a dependency reviewers can actually read: a crate that does one thing
  is easier to understand and audit than a grab-bag.

Avoid the extra crate when:

- The code serves one project: plain modules give you the same separation with
  no versioning, no publishing, no supply-chain surface — crates.io is not
  curated, and a five-line dependency is still third-party code.
- The crate's types cross API boundaries between your own crates: an HTTP client
  depending on `url:0.5` will not accept the `Url` your scraper built on
  `url:1.0` — different types, the patterns book's own dependency-hell example.
- You were hoping the compiler optimizes across the split anyway: many tiny
  crates can be slower than one large one, since rustc does not do link-time
  optimization (LTO) by default.

## Idiomatic

```rust
// One file stands in for a crate graph: each `mod` is one published crate,
// `main` is the binary that pulls them in (two lines of Cargo.toml). The
// shape, not the file location, is the idiom.
mod slugify {
    // A `url`-sized crate: one job, stated in its whole public face.
    pub fn slug(input: &str) -> String {
        input
            .chars()
            .map(|c| {
                if c.is_whitespace() {
                    '-'
                } else {
                    c.to_ascii_lowercase()
                }
            })
            .collect()
    }
}

mod wordcount {
    // Another single-purpose crate: count words, nothing else.
    pub fn count(input: &str) -> usize {
        input.split_whitespace().count()
    }
}

fn file_name(title: &str) -> String {
    format!("{}-{}.txt", slugify::slug(title), wordcount::count(title))
}

fn main() {
    assert_eq!(slugify::slug("Hello Rust"), "hello-rust");
    assert_eq!(wordcount::count("one two three"), 3);
    assert_eq!(file_name("Hello Rust"), "hello-rust-2.txt");
    println!("{}", file_name("Hello Rust"));
}
```

## Non-idiomatic

```rust
// The same two functions live inside one grab-bag crate `utils`: whoever
// wants `slug` now takes everything else in the crate with it — and
// everything that gets added later.
mod utils {
    pub fn slug(input: &str) -> String {
        input
            .chars()
            .map(|c| {
                if c.is_whitespace() {
                    '-'
                } else {
                    c.to_ascii_lowercase()
                }
            })
            .collect()
    }

    pub fn count_words(input: &str) -> usize {
        input.split_whitespace().count()
    }

    // Grab-bags never stay small: unrelated helpers pile in and share the
    // one version number and the one audit.
    pub fn pad(left: &str, width: usize) -> String {
        format!("{left:>width$}")
    }
}

fn file_name(title: &str) -> String {
    format!(
        "{}-{}.txt",
        utils::slug(title),
        utils::count_words(title)
    )
}

fn main() {
    assert_eq!(utils::slug("Hello Rust"), "hello-rust");
    assert_eq!(utils::count_words("one two three"), 3);
    assert_eq!(utils::pad("x", 3), "  x");
    assert_eq!(file_name("Hello Rust"), "hello-rust-2.txt");
}
```

Worse — because the crate is the unit of reuse, compilation, and versioning, the
grab-bag prices every consumer for everything it contains: a project that wants
`slug` pulls, compiles, and audits `pad` and every helper that joins it later,
and a fix to any one piece versions the bundle. A single module also keeps
compilation sequential, forfeiting the parallel builds a split allows. But the
patterns book earns its own counterweight, and the title carries it: crates.io
is uncurated (crates "may be poorly written … or be outright malicious"),
versions conflict (the `url` 1.0 / 0.5 `Url` mismatch is dependency hell), and
no default LTO means many small crates can optimize worse than one large one. So
split at reuse boundaries, not at every comma: code this project alone uses
stays a `mod`; the crate boundary is for what genuinely ships twice.

## Related

- [expose-prelude-module](expose-prelude-module.md) — a small crate still needs a curated face; the
  prelude is what keeps its one job easy to import
- [mod-rs-declarations-only](mod-rs-declarations-only.md) — the same "boundaries are contracts" discipline
  one level down, inside a crate
- [avoid-monomorphization-at-crate-boundaries](avoid-monomorphization-at-crate-boundaries.md) — a crate-split cost the
  patterns book does not list: generic bodies recompile per caller across the
  boundary
- [prefer-free-functions-over-doer-objects](prefer-free-functions-over-doer-objects.md) — the same small-one-thing
  instinct applied to a single API instead of a dependency graph

## Sources

Upstream: <https://github.com/rust-unofficial/patterns>

- patterns — src/patterns/structural/small-crates.md: "Prefer small crates that
  do one thing well"; advantages (easier to understand, re-use between projects
  with `url` grown out of Servo, parallel builds since the crate is the
  compilation unit); disadvantages (dependency hell — `Url` from `url:1.0` and
  `url:0.5` are different types, crates.io not curated / possibly malicious, two
  small crates less optimized since LTO is off by default); examples `url`,
  `num_cpus`, `ref_slice`
