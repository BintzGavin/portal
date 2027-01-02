# Local compiler startup

The managed installer builds a local CPython frontend image by default during install or upgrade when the interpreter is compatible. The image contains precompiled compiler implementation modules, not your project or its native output. Direct use of `compiler/install.py` still defaults to source mode.

Use `--source-only` with the managed installer to keep the smaller source installation, or `--precompile` to require a verified image; an incompatible interpreter or image-creation failure in strict mode fails the install. Automatic mode keeps source only for an incompatible interpreter, but an unexpected image-creation or verification failure also fails the install. These choices apply only to install and upgrade. An unsuccessful managed upgrade does not select a new active slot.

At startup the existing source path is used when the runtime is incompatible or a verified image has a different runtime tag. On compatible startup a damaged or unverified image is refused, rather than loaded or treated as a cache miss. `install.py HOME --verify` checks the complete active slot regardless of runtime profile. Keep the image inside its matching SDK slot, recreate it on the target host, and never edit an installed slot.

On one local Linux qualification run, the earlier source installation occupied approximately 1.76 MiB and the automatic image installation 3.33 MiB (about 1.57 MiB of local image bytes). Measured install times were 459 ms for the earlier source default, 374 ms for the explicit source-only profile and 486 ms for the automatic image. Across three small programs, three compiler modes and three repeated one-shot checks per mode, median wall times were 209 ms, 243 ms and 138 ms respectively. This is an observed startup tradeoff, not a guarantee across programs or hosts, and it does not change the generated native code or its execution speed.

## Ordinary project commands

The standard Linux launcher enters the ordinary workspace driver directly for check, test, build, run and effects. Ordinary check and test load compiler implementation modules once per command and run each entry/test in its own fresh compiler process. Project checks still invoke the actual selected native C driver; root/test ordering, diagnostics, package validation and atomic executable replacement are unchanged. There is no new project, generated C or native artifact cache. The compiler implementation image, when separately selected at installation, remains an existing optional local startup profile.

Ordinary build/run keep the native subprocess; native-configured projects use the existing subprocess path. Non-Linux hosts and customized Python startup retain the previous launcher path; independent compiler subprocesses are used when the isolated Linux fork path is unavailable. Explicit typed/graph-v1, classic, standalone compiler and dev commands retain their existing dispatch. Use trusted stable local inputs and the same SDK/source lifetime rules. The change improves startup and multi-root developer iteration, not generated program execution speed.

## Graph project commands

On the supported single-threaded Linux launcher, use `portal check`, `portal effects`, `portal test`, `portal build` and `portal run` directly in a graph-v1 project. The launcher loads the graph frontend once per command. Each root in a multi-root command still gets a separate compiler process; results are emitted in manifest order. Checks still invoke native syntax checking. The explicit `portal fast --roots 1..4 check` option uses bounded independent check waves; ordinary check remains serial. A run starts the executable separately and sends incremental build statistics to stderr. The ordinary edition and explicit --callables retain their own parsers.

Use `portal fast` for the optional [build choices](BUILD.md) or [a session](TEST-SESSION.md) to retain state across commands. A one-shot command keeps no new cache. Use [retained tests](KEEP.md) when you need a last passing executable. A successful ordinary build or run does not certify passing tests.

Switch to the previous 1.19 kit for the previous dispatch implementation. Stop existing sessions before switching.

For generic argument inference failures, the JSON diagnostic and compact assist output include versioned compiler evidence. Shared root failures are grouped only when the complete source-bound packet matches; truncated or unlocated packets remain distinct. This is diagnostic evidence, not a repair or change in type inference.

## Function-scope deferred cleanup

Use `defer` to register a named Portal function that returns `void` in the current lexical block. Arguments are evaluated immediately, once, in source order. Registered calls execute in reverse order on block exit, including normal fallthrough, return, checked error propagation with `?`, and loop break or continue. A registration in a loop body belongs to that iteration.

```portal
fn mark(label:str)->void { print(label); }
fn work()->i64 {
  defer mark("first");
  defer mark("second");
  print("work");
  return 7;
}
fn main()->i64 {
  print_i64(work());
  return 0;
}
```

This prints `worksecondfirst7`. A deferred cleanup can close a reader or release another resource through a named wrapper that explicitly handles its checked result. Imported named Portal functions are supported. Existing calls to a function named `defer(...)` keep their meaning.

A return value is evaluated before cleanup. A block within an arena runs its registered cleanup before that arena ends. Outer block and function cleanup follows in lexical order; existing function-scope cleanup ordering is unchanged. Nested arena values must still be promoted or not escape under the existing ownership rules. Captured mutable handles preserve their identity rather than creating snapshots. If an argument propagates an error before its call is registered, only earlier cleanups run.

Registration is supported in ordinary named functions, conditional branches, loop bodies, and nested arena blocks. Lambda bodies, named workers, policies, and prepared opaque-resource functions remain unsupported. A cleanup must be a named ordinary Portal void function, not an intrinsic, native callback or ignored checked result. Process termination, traps and external side-effect rollback are not guaranteed.

For example, an ordinary file-processing loop can register cleanup after opening a reader, then use `continue`, `break`, or `?` without duplicating the close path. The cleanup wrapper must handle its own checked result.


## Infer generic function arguments

When the declared argument types uniquely determine every type parameter,
call a generic function without spelling out its type arguments:

```portal
fn identity<T>(item:T)->T { return item; }
fn main()->i64{
 let value:i64=42;
 let same:i64=identity(value);
 return same-42;
}
```

Here `identity(value)` selects the same specialization as
`identity::<i64>(value)`. The compiler uses the known argument types,
including typed local variables, checked call results and supported
container shapes. The normal checked compiler still validates the call.

Inference is argument-only: it does not infer a type parameter solely
from the expected result. Use explicit `::<Type>` arguments if a type
is unknown or cannot be inferred uniquely. Conflicting nominal types
or integer widths are not silently converted. Existing explicit calls,
ordinary monomorphization and native execution semantics remain unchanged.


## Native-width local callable values

Local typed and graph-v1 first-class callable signatures and immutable scalar/plain-record captures now accept the seven fixed-width integer types and finite f32, alongside the existing i64/f64 values. This includes checked scalar/plain-record results. For example:

    record Reading { station:u64; signal:f32; }
    fn minimum(threshold:f32)->fn(Reading)->bool {
        arena {
            let captured:f32=threshold;
            return lambda(captured)(x:Reading)->bool{return x.signal>=captured;};
        }
    }
    fn main()->i64 {
        let accept:fn(Reading)->bool=minimum(1.25f32);
        let row:Reading=Reading(18446744073709551615u64,1.5f32);
        if accept(row){print(u64_text(row.station));}
        return 0;
    }

Use portal compiler --callables build or portal compiler --edition graph-v1 build. Existing generic collection algorithms, for example collections::stable_sorted<T>, can use concrete numeric-record comparators without widening values. The region-owned callable environment stores native scalar values in explicitly tagged slots and retains the original region promotion/cleanup rules. Full-range unsigned integers, signed zeros, and finite subnormal values retain their native bits.

The earlier local capture and return restrictions remain. No new native-bound or retained callback signatures/captures, named-worker callable effects, mutable/reference captures, width-bearing vector result callbacks, generic-record type argument or wrapper extensions are introduced. No new foreign ABI or target is promised.

## Immutable nominal boxes and checked recursive results

The local typed and graph-v1 profiles support explicit immutable `box<T>`
references to concrete ordinary nominal records and enums, breaking otherwise
infinite inline declaration layouts. `box_new<T>(value)` constructs a snapshot,
and `box_value<T>(box)` returns its value rather than a mutable proxy.
A single checked result layer can contain a box or a box-containing nominal
record or enum, with ordinary `ok`, `err`, `?`, `is_ok`, `value`, and
`error` operations. Region promotion preserves immutable sharing and uses
iterative promotion for deep acyclic box graphs.

For example:

    enum Chain { End; Next(box<Chain>); }
    fn build(valid:bool)->result<box<Chain>> {
        arena {
            if !valid{return err<box<Chain>>("disabled");}
            let end:box<Chain>=box_new<Chain>(Chain::End);
            return ok<box<Chain>>(box_new<Chain>(Chain::Next(end)));
        }
    }

Use `portal compiler --callables build` or
`portal compiler --edition graph-v1 build`. The ordinary classic profile
does not enable this feature. Only explicit box edges break recursive layouts;
inline cycles and nonnominal targets are rejected. No mutable box dereference,
assignment of a shorter-lived reference into an outer arena, nested result
wrappers, nested collections, optional/frozen-array wrappers, generic record
declarations, first-class callable values, named workers, or
native/retained bindings or policy coexistence is introduced in the box profile.
This is not a new foreign ABI or general garbage collector.

### Named generic functions over immutable boxes

Local typed and graph-v1 programs may reuse named generic functions with
concrete ordinary nominal values, their boxes and supported checked results.
For example, a helper can build or read any eligible concrete nominal box:

    fn snapshot<T>(item:T)->box<T> {
        arena { return box_new<T>(item); }
    }
    fn read<T>(item:box<T>)->T { return box_value<T>(item); }

Use explicit `snapshot::<Chain>(Chain::End)` or argument-only inference
`snapshot(Chain::End)`. Generic functions are finitely specialized before
ordinary concrete box and region checks. Type parameters do not become runtime
tags, erased pointers or new C layouts. A specialization must still have a
concrete ordinary nominal box target, satisfy all region/lifetime rules and
respect the one-result-layer boundary. Generic records remain unsupported.
Existing monomorphic box code does not change.

### Owning vectors of immutable boxed values

Local typed and graph-v1 code supports mutable owning `vec<box<T>>` for a
concrete ordinary nominal target and `vec<T>` for concrete ordinary records or
enums containing immutable boxes. A vector can return directly or through one
checked result layer, and named generic functions can manipulate these vectors.

    fn catalog<T>(item:T)->vec<T> {
        arena {
            let items:vec<T>=vec_new<T>();
            push(items,item);
            return items;
        }
    }
    fn find<T>(items:vec<T>,index:i64)->result<T> {
        return try_get(items,index);
    }

For example, `catalog(box_new<Chain>(Chain::End))` returns a vector holding an
immutable box; callers can add, replace and read slots. Standard `push`, `set`,
`get`, `try_get`, `length`, `same_vec`, `vec_swap`, `try_insert`,
`try_remove`, `try_swap_remove`, `try_pop`, and `try_extend` are available.
Slots own their contained immutable values in the vector's region. Inserting
a value from a shorter-lived region promotes the entire reachable immutable
graph; replacing or removing a slot cannot mutate a previously read snapshot.
A vector can promote into a caller's arena without changing its identity,
including aliases retained by a deferred call. Directly assigning a new child
owned vector to an outer binding remains forbidden.

These owning vectors cannot themselves be nominal fields or inside nested
collections, and are not admitted to maps, reusable text-cell storage, vector
fill, sorting or serialization, first-class callables, named workers,
native/retained bindings or policy. No new foreign ABI or target is introduced.
Existing ordinary vector and monomorphic box behavior does not change.

### Owning maps of immutable boxed values

Local typed and graph-v1 programs may use owning mutable string-keyed
`map<box<T>>`, or signed-i64-keyed `map<i64,box<T>>` for concrete nominal
targets. Both key forms also accept concrete ordinary record or enum values
that contain immutable boxes. Named generic functions can manipulate these
maps, and a map can return directly or through one checked result layer.

    fn index<T>(key:str,item:T)->map<T> {
        arena {
            let entries:map<T>=map_new<T>();
            map_store(entries,key,item);
            return entries;
        }
    }
    fn find_entry<T>(entries:map<T>,key:str)->result<T> {
        return map_find(entries,key);
    }

For example, `index("root",box_new<Chain>(Chain::End))` returns a string-keyed
map with an immutable boxed value. `map_new<i64,box<Chain>>()` constructs an
equivalent map with signed-i64 keys. Ordinary `map_store`, `map_add`,
`map_find`, `map_erase`, `map_length`, `map_keys`, `map_range_keys`, and
`map_keys_unordered` work with these maps. The key snapshot vectors retain
their values after membership changes. Map values are owned in the map's
region; insertion promotes shorter-lived immutable graphs, and replacement
or erase does not mutate a previously read immutable value. Map promotion
to an active ancestor preserves mutable map aliases.

Owning box maps do not support `map_accumulate` (use find and store), arbitrary
key types, nested collections, nominal fields, serialization, first-class
callables, workers, native/retained bindings or policy. The same scoped box
ownership restrictions apply; assigning a new child-owned map to an outer
binding remains forbidden. No new foreign ABI, target or hash algorithm is
introduced. Existing ordinary map and vector behavior does not change.
