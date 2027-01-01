<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/keep-serde-types-local.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Keep wire-format types local to the caller; never let a remote API govern internal types

> TL;DR: parse remote payloads into private, function-local `Response` types and
> convert once into your own domain type — `serde` annotations must not live on
> the types the core of your crate speaks.

## Use when / avoid when

Use when:

- You consume any remote API: define local types that mirror the payload 1:1
  under predictable names (`Response`, `Message`), convert once at the boundary,
  and let wire churn die there — the blast radius of "incoming remote API
  changes" shrinks to one function.
- The wire shape is hostile — nullability everywhere, versions as strings,
  renamed fields: the conversion is where nulls become decisions and strings get
  parsed, exactly once.
- You place those types: keep them below the function's explicit `return`, after
  a marker comment such as `// serde types.`, so a reader can safely skip
  everything about the remote unless something is broken.

Avoid when:

- The type is yours and the wire format happens to match it: serde annotations
  on your own representation are fine — the rule targets types whose content "is
  taken entirely from a remote API or is destined to be sent to one".
- Pass-through is the feature: a proxy or cache that forwards bytes needs no
  invented domain type.
- The mirror types start multiplying past the payload's own structure: keep the
  1:1 relationship between local types and the remote format, or the boundary
  you built to contain churn becomes a second maze.

## Idiomatic

```rust
// The crate's own representation of an image; nobody downstream sees the
// remote's shape.
#[derive(Debug, PartialEq)]
pub struct ImageInfo {
    pub name: String,
    pub version: (u32, u32),
    pub authors: Vec<String>,
}

fn get_image_info(name: &str, payload: &str) -> Result<ImageInfo, String> {
    let response = parse_response(payload)?;
    let info = ImageInfo {
        name: name.to_owned(),
        version: parse_version(&response.ver)?,
        authors: response.authors,
    };
    return Ok(info);

    // serde types: these mirror the remote payload and die with this fn.
    struct Response {
        ver: String,
        authors: Vec<String>,
    }

    fn parse_response(payload: &str) -> Result<Response, String> {
        // Stand-in for serde_json: the remote's field names, the remote's
        // repeated `author` fields.
        let mut response = Response { ver: String::new(), authors: Vec::new() };
        for field in payload.split(';') {
            let (key, value) = field.split_once('=').ok_or("malformed field")?;
            match key {
                "author" => response.authors.push(value.to_owned()),
                "ver" => response.ver = value.to_owned(),
                _ => {}
            }
        }
        if response.ver.is_empty() {
            return Err("missing version field".to_owned());
        }
        Ok(response)
    }

    fn parse_version(raw: &str) -> Result<(u32, u32), String> {
        let mut parts = raw.split('.');
        let major = parts
            .next()
            .ok_or("missing major version")?
            .parse::<u32>()
            .map_err(|err| err.to_string())?;
        let minor = parts
            .next()
            .ok_or("missing minor version")?
            .parse::<u32>()
            .map_err(|err| err.to_string())?;
        Ok((major, minor))
    }
}

fn main() {
    let info = get_image_info("sunset", "author=ada;author=hopper;ver=2.7")
        .unwrap();
    // Core code gets parsed versions and a plain list, not wire strings.
    assert_eq!(info.version, (2, 7));
    assert_eq!(info.authors, ["ada".to_owned(), "hopper".to_owned()]);
}
```

## Non-idiomatic

```rust
// The remote's shape *is* this crate's shape.
#[derive(Debug)]
pub struct ApiResponse {
    pub ver: Option<String>,
    pub author: Option<String>,
}

fn parse(payload: &str) -> ApiResponse {
    let mut api = ApiResponse { ver: None, author: None };
    for field in payload.split(';') {
        if let Some((key, value)) = field.split_once('=') {
            match key {
                "ver" => api.ver = Some(value.to_owned()),
                "author" => api.author = Some(value.to_owned()),
                _ => {}
            }
        }
    }
    api
}

// Every consumer now speaks wire-format: re-checking the remote's
// nullability and re-parsing its strings, forever.
fn version_major(api: &ApiResponse) -> u32 {
    api.ver.as_deref().unwrap_or("0").split('.').next()
        .and_then(|v| v.parse().ok()).unwrap_or(0)
}

fn main() {
    let api = parse("author=ada;ver=2.7");
    assert_eq!(version_major(&api), 2);
    assert_eq!(version_major(&parse("ver=9")), 9);
}
```

Worse: the export is the wire. The payload's nullability infects every call site
(`unwrap_or("0")`, `and_then`, defaults chosen by whoever got there first), the
version stays a string so each consumer re-parses it — or forgets to — and a
rename upstream (`ver` → `version`, `author` → `authors`) is a breaking change
that fans out across every module touching `ApiResponse`. The source states the
rule of thumb directly: `serde` annotations "should not be present on the types
used in the core of a crate" when the content comes from or goes to a remote API
— "Remote APIs should not govern internal representation." The idiomatic version
takes the same churn as a diff inside one private `parse_response`, and the
marker comment tells the next reader they may ignore it.

## Related

- [gate-serde-impls-behind-feature](gate-serde-impls-behind-feature.md) — the companion serde rule: gating the
  impls behind a feature, and who pays to compile them
- [hide-return-representation-behind-newtype-or-impl-trait](hide-return-representation-behind-newtype-or-impl-trait.md) — the same refusal
  to leak a representation you do not control, aimed at return types
- [use-newtype-to-distinguish-same-shaped-values](use-newtype-to-distinguish-same-shaped-values.md) — when the parsed boundary
  value deserves a type of its own instead of a bare string or pair

## Sources

Upstream: <https://github.com/canonical/rust-best-practices>

- rust-best-practices — site/src/code-discipline.md ("Method-specific
  data-structures"): the `get_image_info` example with function-local
  `Response`/`Metadata`/`Release` deserialize types below a `// serde types.`
  marker; standard names `Message`/`Response` for serde structs modelling a
  foreign API; the 1:1 mirroring rule; the closing rule of thumb that serde
  annotations belong off core types because "Remote APIs should not govern
  internal representation"
