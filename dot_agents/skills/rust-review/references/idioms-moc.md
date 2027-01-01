<!-- Vendored from the pkm vault: notes/rust-idioms-moc.md (vault 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note, never this copy. -->

# MOC: Rust idioms — Map of Content

> TL;DR: atomic, compile-verified Rust idiom notes built by the `rust-idioms`
> project; one link per written note, grouped by the decision you are making,
> not by the wave that produced it.

Every note here follows `rust-idioms-recipe`: an imperative rule, a
`Use when / avoid when` payload, and a good/bad example pair verified against a
stable toolchain. All five writing waves are complete: every kept row of
`rust-idioms-ledger` is a note here (the 73 cut rows stay recorded there with
their reasons).

## Propagating errors

- [propagate-errors-with-question-mark](idioms/propagate-errors-with-question-mark.md) — let `?` convert and propagate; keep
  `match` for the calls whose errors you actually handle
- [convert-foreign-errors-early](idioms/convert-foreign-errors-early.md) — convert on the line that produces the
  foreign error, while its context is still in scope
- [return-consumed-argument-in-error](idioms/return-consumed-argument-in-error.md) — a fallible `fn` that moves an argument
  hands it back inside `Err` so the caller can retry
- [collect-first-error](idioms/collect-first-error.md) — collect to `Result<Vec<T>, E>`; it short-circuits at
  the first `Err` for you

## Designing error types

- [avoid-stringly-typed-errors](idioms/avoid-stringly-typed-errors.md) — `String` and `()` are not error types; every
  failure mode gets a variant
- [domain-error-enum-per-crate](idioms/domain-error-enum-per-crate.md) — one crate-wide error enum is the public
  failure vocabulary
- [concrete-error-types-not-erased](idioms/concrete-error-types-not-erased.md) — libraries name a concrete enum; erase to
  a trait object only at the binary root or where an API already returns trait
  objects *(contested; note shows both positions)*
- [error-types-implement-error-send-sync](idioms/error-types-implement-error-send-sync.md) — implement `Error` + `Display`,
  keep `Send + Sync`, never override `description()`
- [error-source-field](idioms/error-source-field.md) — wrap causes in a field named `source`; hide
  dependency types behind an opaque `Internal`
- [error-message-style](idioms/error-message-style.md) — `Display` text: lowercase, verb-first, no trailing
  punctuation — your message may join someone else's line
- [error-result-at-root](idioms/error-result-at-root.md) — declare `Error` and its `Result<T>` alias once, at
  the crate root
- [destructors-never-fail-or-block](idioms/destructors-never-fail-or-block.md) — `Drop` logs and swallows; expose a
  `close()` that returns `Result`

## Panic policy

- [panic-only-unrecoverable](idioms/panic-only-unrecoverable.md) — a panic means the programmer is wrong, never
  the input *(contested; binaries and demos get carve-outs)*
- [unwrap-in-tiny-scopes](idioms/unwrap-in-tiny-scopes.md) — `unwrap()` only where you can see the guarantee
  from the call site; elsewhere `expect` with a reason *(contested; note shows
  both positions)*

## Control flow around `Result`

- [early-returns](idioms/early-returns.md) — guard clauses return early; throw with `return Err(err)`,
  never `Err(err)?`
- [match-over-if-let-else](idioms/match-over-if-let-else.md) — when both branches do work, `match` names every
  case; `if let … else` hides the wildcard
- [return-ok-unit-explicitly](idioms/return-ok-unit-explicitly.md) — end `Result<()>` fns with `Ok(())`; write
  do-nothing arms as `{}`

## When the borrow checker complains

- [avoid-clone-to-satisfy-borrow-checker](idioms/avoid-clone-to-satisfy-borrow-checker.md) — a clone that silences a borrow
  error forks meaning; restructure the borrows instead
- [use-mem-take-to-move-out-of-borrow](idioms/use-mem-take-to-move-out-of-borrow.md) — `mem::take`/`mem::replace` move an
  owned value out through a `&mut`; no clone-and-overwrite
- [phase-split-read-write-borrows](idioms/phase-split-read-write-borrows.md) — split a method into read-then-write
  phases instead of fighting the checker inside one body
- [split-large-structs-for-independent-borrows](idioms/split-large-structs-for-independent-borrows.md) — compose sub-structs so
  helpers borrow only the part they touch
- [no-self-referential-structs](idioms/no-self-referential-structs.md) — store offsets or owned data; a struct
  borrowing its own field is rejected by design

## Borrowed views and `Deref`

- [reserve-deref-for-smart-pointers](idioms/reserve-deref-for-smart-pointers.md) — `Deref` is for smart pointers, not
  pseudo-inheritance or coercion tricks
- [implement-deref-to-expose-borrowed-view](idioms/implement-deref-to-expose-borrowed-view.md) — an owning collection derefs to
  its borrowed view: `Vec<T>`→`[T]`, `String`→`str`
- [freeze-ownership-with-deref-only-newtype](idioms/freeze-ownership-with-deref-only-newtype.md) — wrap a finalized value in a
  `Deref`-only newtype (one-field wrapper struct) so callers read it but cannot
  mutate it

## Types that carry meaning

- [use-newtype-to-distinguish-same-shaped-values](idioms/use-newtype-to-distinguish-same-shaped-values.md) — confusing two same-typed
  values would be a bug: wrap them, don't alias them
- [validate-newtypes-at-construction](idioms/validate-newtypes-at-construction.md) — parse, don't validate: constructors
  return `Result`, invariants hold thereafter
- [box-recursive-types](idioms/box-recursive-types.md) — box the recursive edge; a type cannot embed itself
- [keep-sum-types-within-one-domain](idioms/keep-sum-types-within-one-domain.md) — one enum, one family of choices; a
  god-enum makes every `match` know everything

## Where mutability lives

- [scope-mut-to-construction](idioms/scope-mut-to-construction.md) — `let mut` for building, immutable for living
- [shadow-mut-as-immutable-after-setup](idioms/shadow-mut-as-immutable-after-setup.md) — once setup is done, `let x = x;`
  locks the value down
- [shadowing-discipline](idioms/shadowing-discipline.md) — shadow at most once, same concept, never type
  ping-pong
- [show-mutation-in-self-receiver](idioms/show-mutation-in-self-receiver.md) — `&mut self` promises change, `&self`
  promises none
- [rebind-to-control-closure-capture](idioms/rebind-to-control-closure-capture.md) — rebind at the call site to choose move
  vs clone vs borrow into a closure
- [move-closures-when-capturing-ownership](idioms/move-closures-when-capturing-ownership.md) — a closure that outlives or
  consumes what it captures needs `move`

## Shared mutability and globals

- [prefer-mut-plumbing-over-rc-refcell](idioms/prefer-mut-plumbing-over-rc-refcell.md) — thread `&mut` explicitly;
  `Rc<RefCell<T>>` trades compile-time checks for runtime panics *(contested;
  note shows both positions)*
- [wrap-shared-mutability-at-boundary](idioms/wrap-shared-mutability-at-boundary.md) — expose a newtype over `Mutex`, not
  raw `Arc<Mutex<_>>` fields
- [cell-replace-to-mutate-behind-shared-ref](idioms/cell-replace-to-mutate-behind-shared-ref.md) — `Cell::replace`/`take` swap
  non-`Copy` fields through a shared reference
- [break-rc-cycles-with-weak](idioms/break-rc-cycles-with-weak.md) — back-references `upgrade()` from `Weak`;
  child-pointing-up is a leak
- [lazy-init-globals-with-once-lock](idioms/lazy-init-globals-with-once-lock.md) — `OnceCell`/`OnceLock` for lazy init
  (plus `Mutex` when shared), never `static mut`
- [avoid-global-mutable-state](idioms/avoid-global-mutable-state.md) — thread config and state through arguments;
  Singleton globals are hidden coupling
- [intern-shared-immutable-state-with-rc](idioms/intern-shared-immutable-state-with-rc.md) — share bulk immutable data behind
  an `Rc` cache (Flyweight) instead of copying per instance

## Resource and view lifetimes

- [release-resources-in-drop](idioms/release-resources-in-drop.md) — cleanup in `Drop`: guards release on every
  exit path
- [avoid-explicit-drop](idioms/avoid-explicit-drop.md) — end borrows with scopes, not scattered `drop()`
  calls
- [no-raw-pointer-caching](idioms/no-raw-pointer-caching.md) — a cached `*const` into a growing `Vec` dangles;
  re-resolve from indices

## Iterators and combinators

- [prefer-iterator-adapters-over-loops](idioms/prefer-iterator-adapters-over-loops.md) — combinators say what the pipeline
  does, by default; a loop when it reads better *(contested; note shows both
  positions)*
- [de-nest-combinator-chains](idioms/de-nest-combinator-chains.md) — name intermediate stages; don't push domain
  steps off the right edge
- [implement-std-iterator-trait](idioms/implement-std-iterator-trait.md) — custom traversal is `Iterator` with `next`,
  never a private iterator interface
- [implement-iterator-trio-for-collections](idioms/implement-iterator-trio-for-collections.md) — a collection offers
  `iter`/`iter_mut`/`into_iter` and all three `IntoIterator` impls
- [treat-option-as-zero-or-one-iterator](idioms/treat-option-as-zero-or-one-iterator.md) — `Option` as a 0/1 iterator is
  `extend`/`chain` glue; elsewhere `if let` reads better *(contested; note shows
  both positions)*
- [avoid-intermediate-collections](idioms/avoid-intermediate-collections.md) — keep the pipeline lazy; `collect` only
  where the collection is actually consumed
- [reuse-accumulator-in-recursion](idioms/reuse-accumulator-in-recursion.md) — thread an accumulator through recursive
  calls instead of concatenating fresh vectors on the way back up

## Collections and values

- [use-cow-to-clone-only-on-write](idioms/use-cow-to-clone-only-on-write.md) — borrow by default; `to_mut()` clones only
  when modification really happens
- [set-as-map-via-borrow](idioms/set-as-map-via-borrow.md) — `HashSet` keyed lookup via `Borrow`:
  `contains(&str_key)` without cloning keys into a map
- [construct-empty-vec-with-new](idioms/construct-empty-vec-with-new.md) — `Vec::new()` for setup, `with_capacity(n)`
  when sized; not `vec![]`
- [store-values-borrow-at-use-site](idioms/store-values-borrow-at-use-site.md) — own in the binding, take `&` where used;
  don't entangle the binding early
- [populate-structs-in-field-order](idioms/populate-structs-in-field-order.md) — fill fields in declaration order,
  shorthand where possible

## Designing a function signature

- [accept-borrowed-types-in-signatures](idioms/accept-borrowed-types-in-signatures.md) — take `&str`/`&[T]`/`&T`, return
  owned: accept the widest type, hand back what you built
- [let-callers-own-allocations](idioms/let-callers-own-allocations.md) — take what you need, borrow the rest; the
  caller supplies the allocation, not your body
- [mutate-through-mut-references](idioms/mutate-through-mut-references.md) — change the caller's data in place through
  `&mut` instead of returning a rebuilt copy
- [pass-read-write-by-value](idioms/pass-read-write-by-value.md) — take `R: Read` / `W: Write` by value; callers
  can still hand in `&mut` sources
- [generics-minimize-parameter-assumptions](idioms/generics-minimize-parameter-assumptions.md) — bound the capability you use
  (`impl IntoIterator`), not the container you imagined *(contested; note shows
  both positions)*
- [avoid-monomorphization-at-crate-boundaries](idioms/avoid-monomorphization-at-crate-boundaries.md) — keep public faces concrete (a
  generic body recompiles per caller type); funnel generics through a `&mut dyn`
  core *(contested; note shows both positions)*
- [express-preconditions-in-signature](idioms/express-preconditions-in-signature.md) — demand the proof in the parameter
  type (`&User`, not `Option<&User>` that swallows `None`)
- [hide-generic-params-where-possible](idioms/hide-generic-params-where-possible.md) — elision and `impl Trait` hide type
  parameters; lifetimes stay visible
- [context-parameters-first](idioms/context-parameters-first.md) — threaded context goes first; several threads of
  it become one `Ctx`
- [push-control-flow-to-caller](idioms/push-control-flow-to-caller.md) — no hidden `if` inside the callee; the call
  site branches
- [return-values-not-out-params](idioms/return-values-not-out-params.md) — multiple results come back as tuple or
  struct, never through `&mut` out-params
- [return-intermediate-results](idioms/return-intermediate-results.md) — hand back the offset/remainder the caller
  plausibly wants; discarding it forces a re-scan
- [accept-callbacks-as-generic-fn-traits](idioms/accept-callbacks-as-generic-fn-traits.md) — accept `impl Fn`/`FnMut`/`FnOnce`;
  `fn` pointers reject every capturing closure
- [return-closures-as-impl-fn](idioms/return-closures-as-impl-fn.md) — return `impl Fn`; naming or boxing the type
  is rarely needed
- [pattern-match-params-in-body](idioms/pattern-match-params-in-body.md) — destructure tuple/struct params on the
  body's first line; the signature states the type, not the dissection

## Taming argument lists

- [replace-bool-params-with-named-types](idioms/replace-bool-params-with-named-types.md) — `new(Small, Round)` says what
  `new(false, true)` hides
- [split-function-called-with-literal-bool](idioms/split-function-called-with-literal-bool.md) — every caller passes the same
  literal? Split into two functions
- [config-struct-over-many-params](idioms/config-struct-over-many-params.md) — many optional parameters become one
  `Config` struct the caller builds
- [model-optional-arguments-with-builders-or-options](idioms/model-optional-arguments-with-builders-or-options.md) — builders or
  `Option<T>` params, not trait-per-arity overloading *(contested; note shows
  both positions)*
- [model-flag-sets-with-bitflags](idioms/model-flag-sets-with-bitflags.md) — a set of flags is a bitflags newtype, not
  an enum with discriminant arithmetic

## Constructing values

- [provide-new-associated-constructors](idioms/provide-new-associated-constructors.md) — `new()` plus named `from_`/variant
  factories are the public construction surface *(contested; note shows both
  positions)*
- [prefer-default-over-zero-arg-new](idioms/prefer-default-over-zero-arg-new.md) — a sensible empty value belongs in
  `Default`, not a zero-arg `new` *(contested; note shows both positions)*
- [implement-default-for-composeable-types](idioms/implement-default-for-composeable-types.md) — `Default` is what makes
  `..Default::default()` and `*_or_default` compose
- [use-builder-for-complex-construction](idioms/use-builder-for-complex-construction.md) — many optional parts, validation, or
  flavors call for a builder *(contested; note shows both positions)*
- [builder-setters-consume-self](idioms/builder-setters-consume-self.md) — chain with `with_x(self) -> Self`; keep
  `&mut self` builders for non-consuming use *(contested; note shows both
  positions)*
- [hide-builder-constructor-behind-type-builder](idioms/hide-builder-constructor-behind-type-builder.md) — `MyType::builder()`, never
  a public `MyTypeBuilder::new()`
- [simple-factory-function-returns-enum-or-dyn](idioms/simple-factory-function-returns-enum-or-dyn.md) — runtime product choice: a
  plain function returning an enum or `Box<dyn Trait>`

## Conversions and operator traits

- [implement-from-and-tryfrom-not-into](idioms/implement-from-and-tryfrom-not-into.md) — implement `From`/`TryFrom` on the
  more specific type; the blanket impls give `Into`/`TryInto`
- [use-tryfrom-for-fallible-conversions](idioms/use-tryfrom-for-fallible-conversions.md) — a conversion that can fail is
  `TryFrom`; `From` that panics breaks its contract *(contested; note shows both
  positions)*
- [implement-fromiterator-and-extend](idioms/implement-fromiterator-and-extend.md) — collection-like types implement
  `FromIterator` and `Extend` so `.collect()` and `.extend()` work
- [derive-common-traits-on-data-types](idioms/derive-common-traits-on-data-types.md) — derive `Debug`/`Clone`/comparison
  eagerly on data; `Copy` stops at the resource boundary *(contested; note shows
  both positions)*
- [overload-operators-only-with-matching-semantics](idioms/overload-operators-only-with-matching-semantics.md) — implement `std::ops`
  only where the operator symbol keeps its usual meaning

## Trait design and dispatch

- [prefer-static-dispatch-trait-objects-when-open](idioms/prefer-static-dispatch-trait-objects-when-open.md) — static dispatch when
  types are known; `Box<dyn Trait>` for the open set *(contested; note shows
  both positions)*
- [use-dyn-for-heterogeneous-collections](idioms/use-dyn-for-heterogeneous-collections.md) — heterogeneous collections need
  `dyn` or an enum; generics are not subclasses
- [bind-dyn-trait-in-binding-for-stack-dispatch](idioms/bind-dyn-trait-in-binding-for-stack-dispatch.md) — `&mut dyn Trait` on the
  binding gets dynamic dispatch without a heap allocation
- [keep-public-traits-object-safe](idioms/keep-public-traits-object-safe.md) — keep public traits object-safe
  (dyn-compatible); quarantine generic methods with `where Self: Sized`
- [avoid-downcasting-trait-objects](idioms/avoid-downcasting-trait-objects.md) — reaching for `downcast_ref` means the
  trait is missing the behavior *(contested; note shows both positions)*
- [share-behavior-via-traits-not-struct-hierarchies](idioms/share-behavior-via-traits-not-struct-hierarchies.md) — trait impls share
  behavior; embedded-struct forwarding emulates inheritance and fails Liskov
- [seal-traits-for-controlled-extension](idioms/seal-traits-for-controlled-extension.md) — `pub trait Sealed` when downstream
  must not add implementations
- [grant-capabilities-with-blanket-impls](idioms/grant-capabilities-with-blanket-impls.md) — `impl<T: Bound> Trait for T`
  grants a capability to everything that already qualifies
- [extend-foreign-types-via-extension-traits](idioms/extend-foreign-types-via-extension-traits.md) — methods on foreign types come
  from an extension trait, not a free function
- [bundle-bounds-behind-named-traits](idioms/bundle-bounds-behind-named-traits.md) — a bound list that spans a line becomes
  one named trait with a blanket impl
- [declare-supertrait-bounds](idioms/declare-supertrait-bounds.md) — supertraits so every implementation inherits
  the capabilities it needs
- [model-trait-outputs-as-associated-types](idioms/model-trait-outputs-as-associated-types.md) — one output per implementor means
  an associated type; a generic parameter only for multiple inputs
- [encode-typestate-in-generic-parameter](idioms/encode-typestate-in-generic-parameter.md) — protocol state in a type-only
  `PhantomData` parameter: illegal calls don't compile

## API surface and future-proofing

- [keep-struct-fields-private-unless-data-only](idioms/keep-struct-fields-private-unless-data-only.md) — fields stay private behind
  an invariant; public fields only for genuine data-transfer structs
- [no-redundant-trait-bounds-on-data-structs](idioms/no-redundant-trait-bounds-on-data-structs.md) — don't repeat `Clone`/`Debug`
  as struct bounds; require them where used
- [hide-return-representation-behind-newtype-or-impl-trait](idioms/hide-return-representation-behind-newtype-or-impl-trait.md) — return a newtype
  or `impl Trait`, not `Enumerate<Skip<I>>` *(contested; note shows both
  positions)*
- [mark-public-types-non-exhaustive](idioms/mark-public-types-non-exhaustive.md) — `#[non_exhaustive]` when adding fields
  or variants must stay a non-breaking change
- [keep-published-types-send-sync](idioms/keep-published-types-send-sync.md) — publish `Send + Sync` types or document
  why not; assert it for raw-pointer wrappers *(contested; note shows both
  positions)*
- [gate-serde-impls-behind-feature](idioms/gate-serde-impls-behind-feature.md) — `Serialize`/`Deserialize` behind a
  `serde` feature; never force the dependency on consumers
- [keep-serde-types-local](idioms/keep-serde-types-local.md) — wire-format types live at the caller's edge; a
  remote API never dictates internal types
- [expose-prelude-module](idioms/expose-prelude-module.md) — a `prelude` module re-exports what every user
  needs in one `use`
- [smart-pointers-no-shadowed-inherent-methods](idioms/smart-pointers-no-shadowed-inherent-methods.md) — a smart pointer gets no
  inherent method `Deref` would shadow
- [prefer-methods-over-free-functions](idioms/prefer-methods-over-free-functions.md) — when the receiver's state outlives
  the call, it wants a method *(contested; note shows both positions)*
- [prefer-free-functions-over-doer-objects](idioms/prefer-free-functions-over-doer-objects.md) — structs hold state; behavior in
  a `ThingDoer::do_thing()` belongs as a free function *(contested; note shows
  both positions)*

## Rendering GoF patterns: creational

Human-readable counterparts — each GoF (Gang of Four) pattern's OOP origin,
structure, and full verdict — are in [rust-design-patterns-moc](../../rust-patterns/references/patterns-moc.md).

Prior question for all three GoF sections:

- [skip-gof-patterns-rust-features-cover](idioms/skip-gof-patterns-rust-features-cover.md) — check whether enums, iterators,
  `Drop`, or closures already cover the pattern before naming it *(contested;
  note shows both positions)*

- [abstract-factory-via-associated-types](idioms/abstract-factory-via-associated-types.md) — a product family is one trait with
  associated types; mixing families then fails to compile

- [factory-method-as-default-trait-method](idioms/factory-method-as-default-trait-method.md) — the algorithm picks *when* to
  create, a trait method picks *what*

- [rebuild-structures-with-fold-trait](idioms/rebuild-structures-with-fold-trait.md) — rebuild trees through a `fold_*`
  trait; one traversal, operations only state their changes

## Rendering GoF patterns: structural

- [render-composite-as-trait-object-tree](idioms/render-composite-as-trait-object-tree.md) — uniform leaves and containers are
  `Vec<Box<dyn Component>>`, `add` takes `impl Component + 'static`
- [render-adapter-over-local-target-trait](idioms/render-adapter-over-local-target-trait.md) — the target trait lives in your
  crate and is implemented for the foreign adaptee
- [split-bridge-only-when-both-dimensions-vary](idioms/split-bridge-only-when-both-dimensions-vary.md) — split abstraction from
  implementation only when both hierarchies would explode *(contested; note
  shows both positions)*
- [render-decorator-as-wrapping-impl](idioms/render-decorator-as-wrapping-impl.md) — cross-cutting behavior wraps another
  impl of the same trait; std I/O stacking is the model
- [gate-service-with-proxy-same-trait](idioms/gate-service-with-proxy-same-trait.md) — the proxy implements the service's
  own trait, gates, then delegates; clients never change

## Rendering GoF patterns: behavioral

- [render-strategy-as-trait-or-closure](idioms/render-strategy-as-trait-or-closure.md) — a trait bound or a stored
  `fn`/closure, never an abstract-class hierarchy *(contested; note shows both
  positions)*
- [use-visitor-only-for-open-type-sets](idioms/use-visitor-only-for-open-type-sets.md) — `match` on your enums is the
  default; Visitor earns its keep only on open/foreign sets *(contested; note
  shows both positions)*
- [render-command-objects-for-deferred-undo](idioms/render-command-objects-for-deferred-undo.md) — deferred, undoable actions are
  objects (or closures) taking context in `execute`
- [render-observer-as-closure-or-trait-bus](idioms/render-observer-as-closure-or-trait-bus.md) — a closure registry or a
  `Send + Sync` bus; deregister or hold `Weak` against leaks
- [prefer-enum-state-machines-over-state-objects](idioms/prefer-enum-state-machines-over-state-objects.md) — a closed machine is enums +
  `match`; `Box<dyn State>` only for open state sets *(contested; note shows
  both positions)*
- [chain-handlers-only-when-order-is-domain-data](idioms/chain-handlers-only-when-order-is-domain-data.md) — a linked handler chain
  only when dispatch order is itself domain data
- [mediator-owns-components-top-down](idioms/mediator-owns-components-top-down.md) — the mediator owns its components and
  passes itself per call; no `Rc<RefCell<_>>` mesh *(contested; note shows both
  positions)*
- [render-template-method-as-default-trait-method](idioms/render-template-method-as-default-trait-method.md) — a default trait method is
  the skeleton; Rust has no super-call, and the fix is contested *(note shows
  both positions)*
- [snapshot-state-with-serialize](idioms/snapshot-state-with-serialize.md) — a Memento is a `Clone`/`Serialize`
  snapshot; hand-rolled memento types rot
- [express-problems-as-mini-language](idioms/express-problems-as-mini-language.md) — when ad-hoc branching recurs, the
  problem wants an interpreter (or a macro)

## Imports and module hygiene

- [no-glob-imports](idioms/no-glob-imports.md) — import items explicitly; globs turn upstream changes
  into mystery name-clashes
- [mod-rs-declarations-only](idioms/mod-rs-declarations-only.md) — `mod.rs` declares and re-exports; definitions
  live in the module files
- [use-self-alias-in-impls](idioms/use-self-alias-in-impls.md) — `Self` inside `impl` blocks survives renaming
  the type
- [name-multiline-condition-halves](idioms/name-multiline-condition-halves.md) — a multi-line condition gets named
  boolean halves, not a detached wrapped guard
- [inline-single-use-helpers](idioms/inline-single-use-helpers.md) — a helper used once is a block, not a function

## Pattern matching

- [match-exhaustively-on-internal-enums](idioms/match-exhaustively-on-internal-enums.md) — no `_` arm on internal enums: new
  variants should break the build
- [dereference-explicitly-in-patterns](idioms/dereference-explicitly-in-patterns.md) — write `*x` in patterns rather than
  borrowing to match
- [destructure-tuples-not-index](idioms/destructure-tuples-not-index.md) — name the parts at binding; `.0`/`.1` chains
  hide transposition bugs
- [tuple-match-decision-tables](idioms/tuple-match-decision-tables.md) — encode two-input decisions as `match (a, b)`
  rows, not nested matches

## Naming and annotations

- [name-lifetimes-from-references](idioms/name-lifetimes-from-references.md) — lifetimes get the reference's role:
  `'db`, `'ctx`, not `'a`
- [minimal-type-annotations](idioms/minimal-type-annotations.md) — annotate only what inference cannot decide
- [name-overflow-behavior-explicitly](idioms/name-overflow-behavior-explicitly.md) — where overflow is plausible, choose
  `checked_`/`saturating_`/`wrapping_` visibly
- [annotate-must-use-on-discarded-returns](idioms/annotate-must-use-on-discarded-returns.md) — `#[must_use]` where ignoring the
  return value is a bug; `#[must_use = "…"]` says why

## Unsafe code policy

- [contain-unsafe-in-minimal-module](idioms/contain-unsafe-in-minimal-module.md) — confine `unsafe` to the smallest module
  that upholds the invariants; callers meet only the safe façade
- [document-unsafe-preconditions](idioms/document-unsafe-preconditions.md) — every `unsafe fn`/block carries the
  `// SAFETY:` contract it depends on; speed alone never justifies `unsafe`
- [forbid-unsafe-crate-wide](idioms/forbid-unsafe-crate-wide.md) — `#![forbid(unsafe_code)]` at the root when the
  crate must contain none; enforcement beats review discipline

## Crossing the FFI boundary

The foreign function interface (FFI): calling C from Rust and exposing Rust to
C.

- [accept-ffi-strings-as-borrowed-cstr](idioms/accept-ffi-strings-as-borrowed-cstr.md) — turn `*const c_char` into `&CStr`
  inside a minimal `unsafe` block; validate before use
- [keep-cstring-alive-across-ffi-call](idioms/keep-cstring-alive-across-ffi-call.md) — bind the `CString` so it outlives the
  call; hand C a `Vec<u8>` when it may write
- [export-opaque-pointer-apis](idioms/export-opaque-pointer-apis.md) — hand out opaque pointers Rust owns; plain
  caller-owned data crosses as transparent `#[repr(C)]` values
- [consolidate-exported-types-into-one-wrapper](idioms/consolidate-exported-types-into-one-wrapper.md) — fold related exported
  handles into one wrapper so no cross-type lifetime can be violated in C
- [map-rust-errors-to-ffi-int-codes](idioms/map-rust-errors-to-ffi-int-codes.md) — error enums become C int codes at the
  boundary, with a description accessor

## Crate structure and lint policy

- [prefer-small-single-purpose-crates](idioms/prefer-small-single-purpose-crates.md) — split at reuse boundaries, but weigh
  the dependency hell: two versions of the same crate are incompatible types
- [keep-lint-policy-out-of-crate-source](idioms/keep-lint-policy-out-of-crate-source.md) — `-D warnings` belongs in CI; a
  published crate denies *named* lints, never `deny(warnings)` *(contested; note
  shows both positions)*

## Metaprogramming

- [collapse-boilerplate-with-macro-rules](idioms/collapse-boilerplate-with-macro-rules.md) — functions first, traits second,
  `macro_rules!` only for repetition the type system cannot abstract

## Performance and async

- [benchmark-data-structure-choices](idioms/benchmark-data-structure-choices.md) — measure candidates at real sizes; folk
  wisdom guesses wrong
- [prefer-vec-over-std-linkedlist](idioms/prefer-vec-over-std-linkedlist.md) — `Vec`/`VecDeque` by default; `LinkedList`
  only for proven O(1) splice needs
- [buffer-raw-file-io](idioms/buffer-raw-file-io.md) — `BufReader`/`BufWriter` around `File`; raw per-line
  I/O is a syscall per crumb
- [prefer-format-macro-over-string-push](idioms/prefer-format-macro-over-string-push.md) — `format!` builds strings; pre-sized
  pushing only once measurement asks for it
- [keep-await-points-clean](idioms/keep-await-points-clean.md) — never block inside `async`; don't hold `!Send`
  values or thread-locals across `.await`

## Related

- `rust-idioms` — the project these notes serve
- `rust-idioms-ledger` — the backlog; status of every row, kept or cut
- `rust-idioms-recipe` — the contract each note's shape and verification
  follow
- [software-architecture-moc](../../rust-architecture/references/architecture-moc.md) — the corpus one level up: these rules assume an
  application structure; that MOC picks it (dependency arrows, side-effect
  boundaries, topologies), one note per architecture

## References

Not a research note — no external claims of its own; every factual claim lives
in a linked note with its chapter-level `## Sources` citations.
