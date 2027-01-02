# Portal 1.22.0-rc.108 · source release scope

This is a source-only release candidate derived from earlier Portal kits. It retains the standard packages. This revision selects runtime components during closed graph-v1 monolithic compilation. Incremental, debug, prepared and policy builds keep the full runtime umbrella. Use the matching SDK headers when rebuilding generated C. Older demonstration directories, generated snapshots and historical tutorials remain in that private archive. See the [current walkthrough](PORTAL-GETTING-STARTED.md), [notice handling](NOTICES.md), [historical source claims](PORTAL-SOURCE-PROVENANCE.json) and [Unicode input hashes](UNICODE-PROVENANCE.json). Project source is Apache-2.0; the Unicode material retains its own notices.

The proposed initial environment is trusted Debian 13.7, Linux 6.18.64 x86-64 with glibc 2.41, CPython 3.12.14 and GCC 14.2.0. The local probe also recognizes CPython 3.12.16 and CPython 3.13.5 and Clang 19.1.7 with GNU system tools. The probe checks installed files, a version profile and two native programs. It does not authenticate a distribution, identify the complete toolchain or certify another host. No support commitment, second host, other OS, cross-compilation, musl or other architecture is approved.

CLI revision 1 covers --version, --version --json, support, pack and graph-v1 check, build, test, add, update and package-check. Machine consumers must check the exit status and expected schema. Treat missing JSON, a failed command or an unknown revision as failure. Human wording can change. portal-version-1 separates installed digest and source digest. The local precompiled image affects only the former. portal-support-1 has pass, fail and not_run stages. The separate portal-notices helper is experimental.

Use graph-v1 source, lock format 1 and source transport format 1. All inputs and dependencies must remain stable during an operation. Pack covers the entry and each test, all verified pins and explicitly selected regular data. Source snapshots have a 10,000-file and 64 MiB limit. Up to 256 additional data files may be selected within the 64 MiB payload limit. Symlinks and native project configurations are unsupported. Rebuild for each new target, toolchain and SDK. The local C11 source adapter requires an exact header signature and synchronous borrowed byte spans. Do not retain borrowed pointers. No binary ABI is promised across versions.

Build only trusted code. Tests and native tools can execute programs with your privileges. Changes between checks can escape detection. Restart sessions when changing SDKs or toolchains. The SDK and output files are unsigned. The scope excludes concurrent writers and network filesystem guarantees.

The source provenance record preserves historical filenames. This revision uses Portal names. Rebuild policy modules together with their hosts. The binary ABI remains rebuild-required.

## Local enum callables and exact package parse reuse

Local typed and graph-v1 Portal callables accept statically checked nominal enums, including eligible owned record/result values and immutable captures. Enum-bearing callable signatures or captures remain excluded with native bindings. See [module enums and package parsing](PACKAGE.md#export-an-enum-from-a-module). Qualified package import parses may be reused only within one graph compiler invocation on exact source text; both original file/pin verification passes still occur, with no new cross-invocation cache or native binding support.

## JSON document storage

This revision keeps the existing document API and the same byte, text, node and depth limits. The runtime uses bounded internal node IDs. Large objects share a key index for duplicate checks, reads and writes. Positional reads can build a separate array of child IDs. Sibling traversal and serialization retain insertion order. No new dependencies are required.

String scanning and serialization share a checked span scanner for quotation marks, backslashes and unescaped C0 control bytes. On the qualified Linux x86-64 GNU host it uses baseline SSE2 and optional CPU/OS-detected AVX2 for long spans; the portable tail/fallback uses bounded word scans. Escaped ordinary runs are appended in bulk. Full-input UTF-8 validation, exact parser error byte offsets, Unicode surrogate handling, duplicate-key checks, ownership and all existing JSON limits remain unchanged. The optimization applies to both document and typed JSON codecs; it introduces no new native dependency or general performance promise.

The first indexed access may scan the whole container. Key probes compare decoded bytes and can still be linear in the worst case. Removing a position can shift later entries. Use jdoc_first and jdoc_next for a sequential pass. The document owns its indexes across caller arena exits. Replacing a subtree discards its child indexes and invalidates descendants. Node IDs are local to one document and are never recycled. Edits still consume cumulative node and text budgets. Reparse periodically when necessary. Do not share mutable documents across threads.

## Reader composition

See [combining regular files](INPUTS.md) for independent regular inputs and owned positional reads. Both retain file_read effects. The original single-reader and borrowing limits are unchanged.

## Immutable whole-file input

On the qualified Linux x86-64 host, whole-file reads can commit their privately read bytes directly as an immutable region slab, allowing existing safe reuse and ancestor ownership transfer. Exact byte and lifetime semantics, explicit copy fallback, trusted synchronous C byte spans and file errors are unchanged. This is not memory mapping, live-file observation, an extension of borrowing or a new native dependency. See [whole-file immutable storage](INPUTS.md#whole-file-immutable-storage).

## Nested immutable concatenation

Closed trees of native builtin concatenation with audited non-mutating leaves may allocate only the final string. Existing byte strings, checked evaluation order, lifetime, effects, failure handling and conservative fallback remain in force. This excludes loop-carried or cross-statement fusion, user/effectful leaf calls and unqualified host or frontend modes. See [nested concatenation](FIELDS.md#nested-concatenation).

## Prepared shared libraries

Optional prepared shared libraries are a GNU GCC-only monolithic graph-v1 feature on the qualified Linux x86-64 GNU host. Build-time closure verification and the normal dynamic loader are separate trust boundaries. Ordinary and other supported Clang build paths remain separately qualified; prepared shared via Clang is explicitly refused. See [native shared preparation](WORKFLOWS.md#optional-prepared-shared-libraries).

## Local filesystem namespace

The four [descriptor-relative local namespace operations](FILESYSTEM.md) support ordinary, typed and graph-v1 Linux GNU native paths, including ordinary and graph incremental builds. They use explicit existing parent directories, fail rather than overwrite a destination, report file_write effects and are refused in worker and live policy bodies. They do not promise a filesystem sandbox or crash durability.

## Bounded regular entry reads

The [bounded regular entry read](FILESYSTEM.md#read-a-bounded-regular-entry) accepts a limit of zero through 64 MiB, returns owned exact bytes on success, and rejects excess growth, read failure or input/final parent descriptor close failure without a partial value. It shares trusted directory path rules and Linux GNU ordinary/typed/graph and ordinary/graph incremental support; file_read effects do not grant worker or live policy access. This is not a concurrent consistency or filesystem isolation guarantee.

## Generic ordered map ranges

The optional [map key range](ORDERING.md#query-a-range-of-map-keys) returns an owned byte-sorted vector for a half-open range of current string keys. It lazily indexes only map types that use the operation; membership changes invalidate it. Ordinary, typed, graph-v1, and ordinary/graph incremental Linux native builds are supported; mutable_collection effects do not grant worker access. Frequent membership changes can rebuild the full index, and an explicit cached snapshot may perform better. No automatic replacement of existing map code.

## Native integer-key generic maps

`map<i64,V>` supports concrete signed integer keys and admissible owning scalar, string or record values. The explicit `map<str,V>` is equivalent to the existing string shorthand. Ordinary, typed and graph-v1 native builds and ordinary/graph incremental builds are qualified; existing legacy scalar maps remain unchanged. The generic operations preserve existing lexical arena restrictions. Integer keys sort by signed order. String map ranges remain string-only; arbitrary key types, workers and native C ABI use are not supported by this addition. See [numeric map guide](NUMBERS.md).

## Native integer map reader lifetimes

The conservative reader-path lifetime pass recognizes owning integer-map payloads as well as existing reusable string maps. It shortens only proven nonescaping read/replace blocks and retains previous lowering when the proof is uncertain. The same lexical cleanup is used on break, continue and scalar return; no new borrowing, ownership or concurrency guarantee. Ordinary, typed and graph-v1 builds qualify this pass. Scoped actual tracked allocation and RSS measurements appear in the release evidence.

## Native byte encodings

The four [binary byte codecs](TEXT.md#binary-byte-encodings) use RFC 4648 standard Base64 and hexadecimal text for arbitrary bytes, including embedded NUL. Decoders reject malformed inputs without returning a partial value. Output ownership uses existing regions. Qualified scope is ordinary, typed and graph-v1 and ordinary/graph incremental builds on the recorded host, plus the local named-worker path. No streaming or cryptography; no new dependency.

## Parallel batches

See [shared task context](TASK-CONTEXT.md) for the six-argument parallel_try_map overload with a count or vector and immutable context. No new runtime dependencies are required. Existing worker and ownership restrictions remain in force.

## Fixed-width integer release boundary

See [fixed-width integer types](NUMBERS.md#fixed-width-integers) for the current numeric contract and explicit exclusions. Evidence covers ordinary and graph-v1 monolithic native builds, ordinary functions in the typed frontend, and the direct trusted local C ABI path. A graph-v1 two-module width program additionally passes one-shot full retained testing and cached full builds, including a header drift refusal with previous output preserved. Ordinary and graph-v1 incremental partitions stage width helper bytes in the common header and bind them to module object and resident dependency fingerprints. Independent tests cover exact reuse, one-module source edits, same-size/same-mtime helper drift, record-layout invalidation, rollback on failures, resident executable and dependency reuse, one-shot and resident retained entry cases, and the existing session SDK drift guard. Native prepare rejects width signatures. This does not extend the host support matrix or qualify additional prepared-native, C dist, callable capture, shared-worker or typed JSON behavior. Existing i64 programs and old support obligations remain unchanged. Check the release qualification record before relying on any additional build configuration.


## Fixed-width transient decimal text

All seven native integer widths use the existing non-retaining text-consumer lowering when a matching decimal producer is directly nested at an audited synchronous built-in. Owning strings, retained values, user/native arguments and other consumers retain their previous semantics. This is a scoped compiler optimization, not a new runtime dependency or an expansion of the numeric ABI. See the fixed-width text section in [NUMBERS.md](NUMBERS.md).

## Full-range unsigned wire values

The compiler exposes `read_u64_le/be` and `buffer_write_u64` for [explicit unsigned wire encoding](INPUTS.md#fixed-width-wire-values). The legacy signed-i64 interpretation is preserved. The new helpers do not silently reinterpret signed values or mutate a buffer after an argument-domain failure. They are qualified with the native full and incremental compiler paths described above; existing task, callable, prepared-native and ownership boundaries remain. No new dependency is required.

## Native binary32 boundary

See [native binary32 floating-point values](FLOAT32.md) for explicit f32 literals, exact and deliberate rounded conversions, finite arithmetic and unsupported boundaries. Evidence covers ordinary and graph-v1 monolithic native builds, ordinary functions in the typed frontend, direct trusted local C float ABI, graph incremental two-module reuse and header invalidation, and full cached builds with header drift refusal. This extends no host support matrix or unqualified callback, worker, typed JSON, prepared native, C distribution or persistent-session capability.

The optional curated SHA-256 binding uses a trusted host OpenSSL libcrypto and its development header; only programs explicitly declaring it link to libcrypto. It accepts up to 64 MiB of bytes and returns a 32-byte digest or an error. Direct use is supported by ordinary and typed monolithic builds; graph programs continue to use the existing explicit prepared local-native bridge. No streaming digest or additional host support is claimed. RC34 records a focused release qualification of this addition.

RC35 qualifies current-region pooling for small immutable text results from concatenation, join and literal replacement. No new host or public API support is claimed. RC34 and RC33 retain their earlier qualification evidence; RC35 records a focused allocation/lifetime and application regression matrix.

RC36 adds the [OS entropy API](ENTROPY.md), using the Linux kernel randomness source with explicit nondeterministic effects and no fallback. It is qualified for native ordinary, typed, graph-v1 and ordinary/graph incremental builds on the same Linux GNU host. No new host, hard real-time, secure memory or broad cryptographic certification is claimed.

RC37 qualifies the [fixed-range buffer patch](INPUTS.md#overwrite-a-fixed-byte-range-in-a-buffer): checked existing-byte overwrite with no growth or partial mutation, existing immutable snapshots and worker-local buffer scope unchanged. Native ordinary, typed, graph-v1 and ordinary/graph incremental paths on the same GNU/Linux host are supported, with an actual local live-policy control. No additional host or general speed claim.

## Experimental reachable prototypes

RC53 adds the explicit opt-in trusted local [reachable prototype partition profile](BUILD.md#experimental-reachable-prototype-partition-headers) for ordinary and graph-v1 incremental native builds. Default full headers and cache keys remain unchanged. Scope is limited to the existing Linux GNU GCC/Clang source and locally precompiled frontend paths; native prepared, arbitrary C macros, shared object-store and persistent-session optimization are not qualified. The profile is not universally faster.

## Nominal record fields containing payload enums

RC54 qualifies [ordinary nonrecursive record fields of payload enums](PAYLOAD-ENUMS.md#ordinary-records-containing-outcomes), including nested ordinary records, cross-module public nominal identities, ordinary named return and checked result/field extraction with arena ownership. Ordinary, typed-callable frontend and graph-v1 GCC/Clang native programs share this local value capability. Wider vector/map/optional/array/generic, named-worker, callable payload/capture, JSON and foreign ABI boundaries remain in force. Old valid nominal declaration layout and C output remain unchanged.

RC55 adds owning string-key and signed-integer-key maps of direct nominal payload enums with active-tag text cells and preserved observing-arena reads. [Keyed outcomes](PAYLOAD-ENUMS.md#keyed-outcomes). Nested product/accumulator, worker and foreign ABI support are not extended.

## Experimental fresh native precompiled header

RC56 adds [fresh native precompiled common headers](BUILD.md#experimental-fresh-native-precompiled-header), explicitly enabled by `PORTAL_INCREMENTAL_HEADER=pch` for ordinary or graph-v1 serial incremental builds on the qualified Linux GNU GCC/Clang host. The existing ordinary dependency scan, nominal layouts and native behavior are retained. An artifact is produced only for at least four missing objects and is disposable, never persisted or distributed. Parallel, prepared native, shared/resident and reachable-prototype builds retain their existing paths. No additional host, default behavior, binary ABI or general performance claim is introduced.

RC57 adds [direct sequential buffered reads](INPUTS.md#append-a-sequential-stream-read-to-a-reusable-buffer) over existing regular, gzip and nonregular readers. Closed, borrowed and invalid count inputs fail before reading; read failures preserve existing logical buffer bytes, but may advance the underlying stream. Existing worker/policy and positional-read constraints remain. On the focused reusable 4 MiB fixture, tracked allocations fell from 1,029 to four, with unchanged peak live block count three across six mode/driver runs; this is not a general throughput claim.

RC58 introduces [function-scope deferred cleanup](FRONTEND.md#function-scope-deferred-cleanup) for named Portal void calls with eager captures, reverse-order normal and checked-error cleanup, and explicit static scope boundaries.

RC59 adds optional retained native runtime-header checks for changed-source editor sessions on qualified local Linux GCC. See [retained check sessions](PROJECT-CHECK.md#retained-check-session-with-native-runtime-headers). Full semantic/native syntax validation and ordinary fallback remain.

RC60 improves [authored module call arity diagnostics](PROJECT-CHECK.md#authored-module-call-arity) on ordinary, typed and graph-v1 compilation. Additional direct-call counts are bounded, reported after a real semantic refusal and are not general multi-error recovery. Successful native output is unchanged.

RC71 extends deferred cleanup to ordinary lexical blocks, loops and arenas. Argument capture and prior function-scope behavior are preserved. See [deferred cleanup](FRONTEND.md#function-scope-deferred-cleanup).

RC72 corrects legacy string-key map replacement at the growth threshold: replacing an existing value does not grow capacity. Key hashing, typed maps, and entry layout are unchanged.

RC78 adds [bounded streaming gzip encoding](INPUTS.md#streaming-gzip-encoding) for ordinary, typed and graph programs on Linux GNU. The optional native zlib dependency is linked on use. Existing gzip readers and file publication semantics are unchanged; no additional platform or general compression speed claim.

RC79 adds [explicit resident native artifact identity reuse](BUILD.md#experimental-resident-native-artifact-identity-reuse) only after complete graph validation and exact generated/native input identity. Live code changes still build normally. Stock deterministic Linux GNU toolchains only; no default change or general native runtime speed claim.

### Native-width named worker payloads

The scoped extension to [native-width numeric workers](TASK-CONTEXT.md#native-width-numeric-workers)
is exercised in monolithic ordinary, typed and graph-v1 builds on Linux GNU GCC and Clang 19.
Native RGB565 rendering and binary32 telemetry calibration applications have
exact byte oracles across 1, 2 and 8 workers. Native controls cover width
limits, f32 signed zero, checked failure and coded failure, alias refusal,
nonempty output refusal, cooperative cancellation and empty batches.
The existing read-worker and forbidden-effect restrictions remain in force.
No other native or build-profile qualification is implied.

### Checked mutable vector append

[try_extend](VECTOR-EXTEND.md) accepts same-type supported mutable vectors,
including self-append and existing text/enum ownership paths. It returns
an appended count, preflights representational slot capacity, reserves once
and copies reference-free values contiguously. The existing fatal allocator
policy and worker/FFI boundaries remain in force. Focused native GCC/Clang
ordinary, typed and graph-v1 application and ownership controls exercise
this extension; other build profiles are not broadly qualified.

## Ordinary project compiler startup

Ordinary check and test on the standard Linux launcher share compiler implementation loading within a single command, but still create a fresh compiler process per root and perform the existing native validation. Source, package, effect and output guarantees remain unchanged. No new persistent cache, native ABI or supported platform is introduced. See [ordinary project startup](FRONTEND.md#ordinary-project-commands).

## Explicit native driver workflow

Use install.py HOME --doctor --cc DRIVER for managed installation, upgrade or selection health checks; the chosen driver must succeed before selecting the SDK. Use portal diagnose --cc DRIVER SOURCE for native stack diagnosis and portal check-session --workspace ROOT --cc DRIVER for fresh native checks with a retained frontend. No explicit driver choice is persisted in the installed slot. The default GCC check-session result receipts and optional native runtime-header mechanisms remain unchanged; explicit-driver sessions do not claim those GCC-only mechanisms. The verified host is Linux x86-64 GNU with pinned Clang 19.1.7. The explicit path does not imply absence of host GCC runtime objects or development headers. No new supported OS, architecture or binary ABI is introduced.

## Fixed-width integer wire vectors

The ordinary, typed-callable and graph-v1 compiler paths support read_vector<T>(data, offset, count, big_endian) and buffer_write_vector<T>(out, vector, big_endian) for i8/u8/i16/u16/i32/u32/i64/u64. The checked reader returns a fresh typed vector; the writer appends to its buffer and returns a checked byte count. Explicit endianness, unaligned byte inputs, representational bounds and existing ownership rules apply; neither operation serializes records or exposes native memory layout. Existing scalar I/O remains available. No worker-policy, foreign ABI or new host guarantee is introduced. See [binary I/O](INPUTS.md).

## Finite floating wire vectors

The same checked read_vector<T> and buffer_write_vector<T> operations additionally support f32 and f64 finite IEEE values. Full byte bounds/representation and nonfinite exponent patterns are checked before allocating a read result or reserving/mutating the write buffer. Signed zeros and subnormal values preserve their wire bits. The ordinary, typed-callable and graph-v1 native paths are qualified on the existing Linux GNU GCC/Clang profile; no new record, worker-policy, foreign ABI or host guarantee is introduced. See [finite floating binary I/O](INPUTS.md#decode-and-append-finite-ieee-floating-vectors).

## Native nested numeric exports

ABI 4 explicitly exports finite f32/f64 scalar results and recursively composed public root numeric/Boolean records, including bounded record-array input/output. Generated host POD types retain declared nesting, validate finite floating and Boolean leaves before work, and stage result fields before publish after normal cleanup. ABI 1–3 retain their previous generated C/header and behavior. Actual native C11/C++11 static/shared and Python ctypes shared consumers are qualified with GCC and Clang on the existing Linux x86-64 GNU profile. See [native ABI 4](BUILD.md#compose-nested-records-and-finite-scalar-values-with-abi-4). No new target, foreign import, callbacks or isolation guarantee.

## Local native-width callables

Typed and graph-v1 local callable signatures, checked scalar/plain-record results and immutable scalar/plain-record captures admit the seven fixed-width integer types and finite f32. Native tagged environment slots use existing region ownership; legacy programs that do not use the new slots retain their emitted C. Qualification is for the existing Linux GNU GCC/Clang paths. See [native-width local callable values](FRONTEND.md#native-width-local-callable-values). No new native-bound or retained callback, worker callable effect, mutable/reference capture, width-bearing vector-result callback, generic-record type argument, foreign ABI or target expansion is introduced.

## Immutable nominal boxes

Local typed and graph-v1 profiles support immutable `box<T>` snapshots for
concrete ordinary nominal records/enums and one checked result layer containing
a box or a box-containing nominal value. Region promotion and tracked cleanup
are retained, including deep acyclic structures. See
[immutable nominal boxes and checked recursive results](FRONTEND.md#immutable-nominal-boxes-and-checked-recursive-results).
Named generic functions may operate on concrete ordinary nominal values,
immutable boxes and their supported checked results in these local profiles.
Finite specialization retains the ordinary concrete layout and ownership
checks. See [named generic functions over immutable boxes](FRONTEND.md#named-generic-functions-over-immutable-boxes).
Owning mutable vectors of concrete immutable boxes or box-containing nominal
records/enums support ordinary indexed reads, slot replacement, insertion,
removal and extension, with alias-preserving vector promotion and stable
immutable reads. Direct and one-layer checked vector returns are supported.
See [owning vectors of immutable boxed values](FRONTEND.md#owning-vectors-of-immutable-boxed-values).
Owning mutable str-keyed or signed-i64-keyed maps of boxes or box-containing
ordinary nominal records/enums support store, add, find, erase, length and key
snapshots/ranges, alias-preserving promotion, direct and one-layer checked
returns, and named generic functions. See [owning maps of immutable boxed values](FRONTEND.md#owning-maps-of-immutable-boxed-values).
Classic, mutable boxes, nested/nominal-field collections, box-map accumulators,
box-vector sorting/fill/reuse, serialization, unsupported wrappers, generic
records, first-class callables, named workers and native/retained/policy
coexistence remain excluded from these box-collection profiles. No new foreign
ABI or target.

## Optional outbound HTTP(S) client

The [http@0.1.0 source package](HTTP.md) is qualified on the existing Linux GNU
ordinary and explicitly typed monolithic compiler with host libcurl 8.14.1
development headers/runtime, asynchronous DNS and TLS. It exposes owned
HTTP response status, raw response headers and binary body with explicit
bounds, checked failure, verified TLS, no automatic redirects or proxy use.
Only explicit use selects the optional libcurl link and network_http effect
in addition to curated_native. Existing loopback HTTP and curated crypto remain
unchanged. Direct graph-v1 curated native admission, incremental builds,
named workers, local/retained native bindings and live policy stay excluded.
No new target or generalized performance claim.
