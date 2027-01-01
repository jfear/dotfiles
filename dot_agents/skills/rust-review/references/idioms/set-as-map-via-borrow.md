<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/set-as-map-via-borrow.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Store a `HashSet` and look up by key type via `Borrow` instead of cloning keys into a map

> TL;DR: implement `Borrow<str>` on a wrapper type, with `Eq`/`Hash` consistent
> with it, collect the wrappers into a `HashSet`, and `set.get(name)` /
> `set.contains(name)` find entries by the key without storing a second copy of
> it.

## Use when / avoid when

Use when:

- You want a struct in an associative container keyed by one of its own fields,
  the key is large or not `Clone`, and cloning it into a `HashMap<K, V>` would
  store it twice.
- You can accept a dedicated wrapper whose `Borrow`, `Eq`, and `Hash` all agree
  on the key field — the three must be consistent, or lookups land in the wrong
  bucket.

Avoid when:

- The rest of the application wants whole-value `Eq`/`Hash`: do not redefine
  them on the domain type to make the set work — the source itself warns this
  "is likely not what you want" and routes you to a
  `struct PersonByName(Person)` wrapper.
- The key is cheap and `Copy`, or you need several indices over the same data: a
  `HashMap` with cloned keys is simpler, and one wrapper per index makes this
  trick multiply.
- The keyed field can mutate after insertion: changing a hashed field strands
  the entry, and here the "key" is hidden inside the value.

## Idiomatic

```rust,run
use std::borrow::Borrow;
use std::collections::HashSet;
use std::hash::{Hash, Hasher};

struct Person {
    name: String,
    age: u32,
}

// Wrapper: equality and hashing look only at the name,
// and Borrow exposes that same key for lookups.
struct PersonByName(Person);

impl Borrow<str> for PersonByName {
    fn borrow(&self) -> &str {
        &self.0.name
    }
}

impl PartialEq for PersonByName {
    fn eq(&self, other: &Self) -> bool {
        self.0.name == other.0.name
    }
}

impl Eq for PersonByName {}

impl Hash for PersonByName {
    fn hash<H: Hasher>(&self, hasher: &mut H) {
        self.0.name.hash(hasher);
    }
}

fn main() {
    let roster: HashSet<PersonByName> = vec![
        Person {
            name: "Ada".to_string(),
            age: 36,
        },
        Person {
            name: "Grace".to_string(),
            age: 45,
        },
    ]
    .into_iter()
    .map(PersonByName)
    .collect();

    // Lookup by the key type: `&str` queries the HashSet<PersonByName>.
    assert!(roster.contains("Ada"));
    let ada = roster.get("Ada").expect("Ada was inserted");
    assert_eq!(ada.0.age, 36);
    assert!(roster.get("Alan").is_none());
    println!("found {} (age {}) by name alone", ada.0.name, ada.0.age);
}
```

## Non-idiomatic

```rust
use std::collections::HashMap;

struct Person {
    name: String,
    age: u32,
}

fn persons_by_name(persons: Vec<Person>) -> HashMap<String, Person> {
    persons.into_iter().map(|p| (p.name.clone(), p)).collect()
}

fn main() {
    let roster = persons_by_name(vec![
        Person {
            name: "Ada".to_string(),
            age: 36,
        },
        Person {
            name: "Grace".to_string(),
            age: 45,
        },
    ]);
    let ada = roster.get("Ada").expect("Ada was inserted");
    assert_eq!(ada.age, 36);
    println!("{} stored with the name kept twice", ada.name);
}
```

Worse: every entry stores the name twice, once as key and once inside the value
— the source names the drawback exactly: "the container contains two copies of
each key, which might be a problem if the keys are large or are not `Clone`".
The tempting middle ground, `HashMap<&str, Person>` borrowing the key out of the
value, has no lifetime you can write: the key would have to borrow from data
living in the same map. The `Borrow` trick sidesteps both: set lookups (`get`,
`contains`, `take`) accept any `Q` the stored type borrows to, hashing the
`&str` on both sides so the lookup lands in the right bucket — which is also why
`Eq` and `Hash` *must* agree with `Borrow`.

## Related

- [no-self-referential-structs](no-self-referential-structs.md) — the impossible `HashMap<&str, Person>` is
  the same violation: a key borrowing from values stored in the same container
- [use-newtype-to-distinguish-same-shaped-values](use-newtype-to-distinguish-same-shaped-values.md) — `PersonByName` is a
  newtype, but here it carries a different equivalence relation, not just a
  different name

## Sources

Upstream: <https://github.com/ferrous-systems/elements-of-rust>

- elements-of-rust — README.md, "Using Sets As Maps": the
  `map(|p| (p.name.clone(), p))` into a `HashMap` and its two-copies-of-each-key
  drawback; why `HashMap<&str, Person>` has no writable lifetime; the
  `HashSet<Person>` with `impl Borrow<str> for Person` giving
  `get(&str) -> Option<&Person>`; the requirement that `Eq` and `Hash` be
  overridden consistently with `Borrow`; the caveat to use a
  `struct PersonByName(Person)` wrapper when whole-value semantics are wanted
  elsewhere
