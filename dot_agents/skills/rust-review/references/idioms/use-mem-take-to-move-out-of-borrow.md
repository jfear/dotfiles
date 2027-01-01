<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/use-mem-take-to-move-out-of-borrow.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Move owned values out of a `&mut` with `mem::take`/`mem::replace`, not clone-and-overwrite

> TL;DR: `mem::take`/`mem::replace` swap a placeholder into the borrow and hand
> you the original value owned — one swap where clone-and-overwrite pays copy
> plus drop.

## Use when / avoid when

Use when:

- You hold a `&mut` to an enum or struct and must build its next value out of
  the current fields: changing a variant in place, swapping a container's
  contents, handing the old value back to the caller.
- Moving out directly fails with E0507 ("cannot move out of … because it is
  borrowed") and the alternative you are considering is a `.clone()`.
- The placeholder left behind is cheap: `String::new()` and `Vec::new()` do not
  allocate, `Option::None` is free.

Avoid when:

- The old value must stay readable behind the borrow — `mem::take` leaves the
  type's `Default` value, visible to everyone still holding a borrow into it.
- The type has no sensible `Default`: use `mem::replace` and name the
  replacement explicitly (`mem::take(name)` is exactly
  `mem::replace(name, String::new())` for a `String`).
- The field is an `Option<T>`: `option.take()` says the same thing shorter.

## Idiomatic

```rust,run
use std::mem;

enum Task {
    Pending { name: String, retries: u8 },
    Done { name: String },
}

fn finish(task: &mut Task) {
    if let Task::Pending { name, retries: 0 } = task {
        *task = Task::Done {
            name: mem::take(name),
        };
    }
}

struct Pizza {
    toppings: Vec<String>,
}

impl Pizza {
    fn replace_toppings(&mut self, toppings: Vec<String>) -> Vec<String> {
        mem::replace(&mut self.toppings, toppings)
    }
}

fn main() {
    let mut task = Task::Pending {
        name: String::from("ship wave 2"),
        retries: 0,
    };
    finish(&mut task);
    if let Task::Done { name } = &task {
        assert_eq!(name, "ship wave 2");
        println!("finished: {name}");
    } else {
        panic!("task should have become Done");
    }

    let mut pizza = Pizza {
        toppings: vec![String::from("pepperoni")],
    };
    let old = pizza.replace_toppings(vec![String::from("fungi")]);
    assert_eq!(old, vec![String::from("pepperoni")]);
    println!("moved out of `&mut` with no clone: {old:?}");
}
```

`mem::take(name)` pulls the `String` out through the `&mut` borrow, leaving an
empty (non-allocating) `String` in its place, so the new `Task::Done` owns the
original buffer. `mem::replace` is the general form — it lets you choose the
placeholder — and `replace_toppings` shows its API shape: the caller receives
the old value owned, no clone on either side.

## Non-idiomatic

```rust
enum Task {
    Pending { name: String, retries: u8 },
    Done { name: String },
}

fn finish(task: &mut Task) {
    if let Task::Pending { name, retries: 0 } = task {
        *task = Task::Done {
            name: name.clone(),
        };
    }
}

fn main() {
    let mut task = Task::Pending {
        name: String::from("ship wave 2"),
        retries: 0,
    };
    finish(&mut task);
    assert!(matches!(task, Task::Done { .. }));
    if let Task::Done { name } = &task {
        println!("same result, but the name was copied: {name}");
    }
}
```

Worse: `name.clone()` allocates a second `String`, copies the bytes, and then
the original is freed the moment `*task` is overwritten — allocate, copy, free,
where `mem::take` does one pointer swap. The result is identical, so nothing
reports the waste; on hot paths with `Vec`s or large enums it is per-call churn.
The clone is only tempting because moving `name` out directly
(`Task::Done { name }`) is E0507 — `mem::take`/`mem::replace` are the sanctioned
way past that error.

## Related

- [avoid-clone-to-satisfy-borrow-checker](avoid-clone-to-satisfy-borrow-checker.md) — the anti-pattern this idiom is the
  named remedy for; the patterns book cross-links them explicitly
- [cell-replace-to-mutate-behind-shared-ref](cell-replace-to-mutate-behind-shared-ref.md) — the same swap when you only
  have `&`, via `Cell::replace`

## Sources

Upstream: <https://github.com/rust-unofficial/patterns> ,
<https://github.com/brndnmtthws/idiomatic-rust-book>

- patterns — src/idioms/mem-replace.md: `a_to_b` and `swizzle` move `name` out
  of `&mut MyEnum` with `mem::take`; motivation names clone-and-overwrite as the
  anti-pattern it removes; `mem::replace(name, String::new())` as the equivalent
  for types without `Default`, and `Option::take()` as the shorter form for
  `Option`s
- idiomatic-rust-book — ch04/pizza/src/main.rs:
  `replace_toppings(&mut self, Vec<String>) -> Vec<String>` returning the old
  topping list via `std::mem::replace`
