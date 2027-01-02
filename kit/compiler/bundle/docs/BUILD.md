# Build choices for trusted local projects

Use the [meter project](PORTAL-GETTING-STARTED.md) after pinning rules. From its directory run `portal build` for a full build, or `portal build --incremental` for per-module objects under .portal/graph-incremental. Both normally write .portal/bin/meter. A failed command can leave a previous executable in place.

Full builds are the baseline. Use [cross-process receipt reuse](CACHED-BUILD.md) for repeated unchanged trusted graph-v1 builds, or the resident session for lower latency. Try incremental builds for repeated edits. An unsupported incremental configuration should be rebuilt in full. Optional --compact and --static-pie require separate host tooling and deployment review. This source variant makes no additional qualification claims for these options.

[Preview an edit](WORKFLOWS.md), [retain an executable only after tests](KEEP.md), [diagnose a project](PROJECT-CHECK.md), [run repeated full builds](FULL-SESSION.md) or [run a retained test session](TEST-SESSION.md). The CLI examples assume the selected installation's bin directory is on PATH.

## Fixed-width integer builds

Ordinary and graph-v1 builds support the seven [fixed-width integer types](NUMBERS.md#fixed-width-integers) in both full and incremental partitions. A width helper snapshot is embedded in the shared program header; its exact contents participate in native object and resident dependency cache keys. A changed helper invalidates every module in that program, whereas body-only edits still reuse unaffected modules. A record layout change invalidates the common ABI. A program with no width helper use keeps its existing native object keys. Verified SDKs and persistent sessions still reject installation drift. Direct trusted compiler builds without a session use the current header bytes. Previously successful outputs remain intact when a build fails. This change does not qualify prepared native width signatures, optional compact/static modes or C distribution for these types.

## Experimental stable function-shard incremental builds

For trusted local graph-v1 development only, opt in directly:

    PORTAL_INCREMENTAL_FUNCTION_SHARDS=1 portal build --incremental
    PORTAL_INCREMENTAL_FUNCTION_SHARDS=1 portal build --incremental --jobs 4

The whole program still runs the canonical frontend, common header and native dependency scan, and successful builds still link the executable. A source module with at least twelve materialized definitions assigns lowered function names to up to four deterministic hash buckets; within a bucket, definition order is preserved. Smaller modules keep their ordinary object. Body-only edits can reuse other units; common ABI, dependency and compiler-key changes still invalidate affected objects. Inspect the build receipt's function_shards and function_shard_fallback fields. The default partition is unchanged. The experimental path rejects prepared native, retained/shared sessions, PCH and reachable-prototype combinations.

Translation-unit-local persistent runtime state is a correctness boundary. When emitted C references the HTTP pool protocol, the whole program keeps its original module partition. The profile also falls back on an unrecognized audited compiler-library identity (185 regular files, excluding the scheduler and bytecode caches), compiler library symlinks or unreviewed tool/include overrides such as CPATH. Future compiler or runtime changes require an explicit audit before updating that digest; do not rewrite it to force activation. The scope is direct trusted single-writer source: the compiler captures and verifies source reads and checks the regular project tree before native work, linking and publication. An observed mutation fails; the launcher may have already read project metadata, and this is not filesystem snapshot isolation or a concurrent-writer sandbox. Keep tools and source stable.

In the qualified local application study, body-edit medians fell from 704 to 618 ms in a clock report and 897 to 668 ms in a JSON report, while smaller document and routing workloads did not show a consistent wall-time gain. JSON cold and common-ABI rebuilds rose from 1,198 to 1,723 ms and 1,029 to 1,616 ms respectively. The clock report base executable grew by 4 KiB (18,632 to 22,728 bytes). These are scoped observations across the measured host and workloads, not a universal build or native runtime speed claim. Cold builds, ABI edits, cache use and executable size may worsen; use ordinary full builds for deployment and retain the existing default when in doubt.

## Experimental reachable prototype partition headers

For trusted local **ordinary compiler** incremental builds or graph-v1 project incremental builds, explicitly opt in:

    PORTAL_INCREMENTAL_PROTOTYPES=reachable portal compiler build main.portal --incremental-dir .portal/objects -o app
    PORTAL_INCREMENTAL_PROTOTYPES=reachable portal build --incremental --jobs 2

The compiler checks the whole program before native reuse. An exact emitter-owned function-prototype inventory lets a translation unit retain only declarations it may reference. The raw conservative identifier scan includes comments and string literals, shared type/runtime/helper code and resolved dependency bytes; a bounded actual compiler preprocessing probe also retains active macro-expanded names. Unknown generated directives, token-pasting or context-sensitive macro forms, include/driver overrides, unusual inventory/dependency forms and prepared native configurations fall back to the complete header. Every non-prototype byte and line count remains intact. Dependency scanning still uses the complete program header. Each actual pruned C translation unit compiles with its own header, and this experimental mode uses a distinct object-cache identity. Common nominal layouts and helper changes still invalidate every affected unit.

This is optional because pruning can be slower on cold builds, exact hits and body-only edits. In two actual fresh alternating development rounds over two separate four-to-six-module applications, ordinary and graph-v1 GCC14.2/Clang19.1.7 builds retained exact native executable bytes. The observed paired median wall-time ratio was 0.59 for local-signature edits (88 to 16 compiled objects in total) and 0.70 for exported-signature edits (52 to 16). Cold, warm and body-only ratios were 1.17, 1.30 and 1.29; common layout changes still recompiled every partition. These are scoped local measurements, not a compiler-wide performance claim. Source paths and native compiler options remain trusted/stable as in the ordinary incremental cache. The ordinary default remains unchanged. Experimental qualification does not extend to hosted, shared object-store, persistent-session, prepared-native optimization or C export paths.

## Experimental fresh native precompiled header

For trusted local serial incremental native builds, explicitly opt in:

    PORTAL_INCREMENTAL_HEADER=pch portal compiler build main.portal --incremental-dir .portal/objects -o app
    PORTAL_INCREMENTAL_HEADER=pch portal build --incremental --jobs 1

A cold build or common ABI edit can require many native C translation units to parse the same generated type, helper and runtime headers. This profile asks the existing qualified Linux GNU GCC or Clang driver to prepare that common header once in the current build's temporary directory. GCC must confirm that the precompiled header was actually loaded; Clang receives the explicit native precompiled-header argument. The generated function body and source line numbering are retained. Compiler-native precompiled headers are never distributed or stored in the incremental cache.

The ordinary complete dependency scan and object inputs are retained. The profile uses distinctly keyed native objects. Header dependencies are checked for changed bytes before and after precompiled-header preparation; an observed change fails closed before publishing objects. Exact cache hits and fewer than four missing objects do not prepare a header. Unknown, script or overridden toolchains, context-sensitive generated or dependency macros, oversize artifacts, unqualified drivers, prepared native, existing reachable-prototype mode, shared/resident builds and parallel jobs fall back to ordinary compilation. If native artifact preparation fails or a compiler does not accept its use, the original native source and flags are used. The artifact is limited to 32 MiB, exists only during that build, and is removed by the existing temporary-directory lifecycle.

On 16 independent paired local application cohorts, the median elapsed-time ratios versus ordinary incremental compilation were 0.723 for cold builds and 0.749 for common-layout rebuilds; exact warm, body-only edit and restored-cache ratios were 1.078, 1.017 and 1.007. All measured output and native artifact comparisons matched. These measurements are scoped to the qualified Linux x86-64 drivers and workloads; there is no universal build or runtime speed claim. Defaults remain unchanged. The profile is not combined with reachable-prototype pruning or parallel native jobs.

## Experimental resident native artifact identity reuse

`portal build-session --graph-full --generated-reuse` (with the existing
SDK/workspace arguments) is an explicit Linux GNU development profile.
On a source edit, the ordinary complete Portal frontend still runs,
including all type, ownership, effect and closed-program validation.
Only if the resulting generated C and native preprocessor output exactly
match a previously successful native build, compiler/target/flags/link
profile, environment and complete observed native dependency contents
and search-path identities match, and the previous local executable
bytes/mode match, may the existing atomic build stage re-use that executable.
The profile never reuses a failed source check or a different C program.

This is not a semantic AST cache and does not skip validation. It may
help comments, whitespace, local refactors or edits to dead closed-program
functions. Changed live generated code always builds natively. The
extra preprocessor pass and complete dependency content checks add cost
to misses, so this is not a default throughput promise. The existing
same-source receipt reuse remains unchanged. The profile is resident,
single-writer with ordinary deterministic stock GCC or Clang (not custom wrappers or plugins), no native binding, no debug, without --events or
--revalidate; no cross-project or hermetic artifact cache. Existing bounded receipt
limits apply. The status field generated_hits is cumulative within the
opt-in session. No additional platform claim.

## Checked native library exports

Embed a trusted scalar/text Portal module in an ordinary Linux x86-64 GNU
C or Python host. The module has no `main`; explicitly select public checked
functions and a symbol prefix:

```json
{"abi":1,"prefix":"quote","exports":["total"]}
```

```portal
pub fn total(units:i64,price:i64)->result<i64>{
 return try_i64_mul(units,price);
}
```

```sh
portal native export quote.portal --manifest exports.json --out native-quote --cc gcc
```

The command builds a local `libquote.so`, `library.h`, emitted C and a receipt
with exact local source, manifest, output and symbol hashes. The destination
must not exist. A normal executable build is unchanged. The initial ABI
supports signed/unsigned integers, Boolean 0/1 and text byte inputs; exported
functions return a checked primitive or text result. C callers supply valid
pointers and caller-owned output. For a text result, insufficient capacity
returns the required length without modifying the output buffer.

| Status | Meaning |
| --- | --- |
| 0 | Success; output valid. |
| 1 | Checked application error. |
| 2 | Invalid supported argument shape (null/length/Boolean). |
| 3 | Captured Portal runtime trap; a later call on this thread can proceed. |
| 4 | Insufficient output space; required byte length returned. |
| 5 | Reentry rejected. |
| 6 | Unexpected internal cleanup invariant; discard outputs and do not invoke this library on that thread again. |

Use the generated `<prefix>_last_error()` byte pointer and
`<prefix>_error_size()` immediately after a failure; copy the bounded,
thread-local bytes before making another call on that thread. Host pointers
must be valid and caller output scalars must not alias other buffers.
Text inputs are bounded to 1 MiB. The trusted host owns authentication,
thread scheduling and resource limits.

Both profiles deliberately reject side effects, native/foreign
bindings, external calls, collections, deferred resources, and callbacks.
ABI 1 excludes records; ABI 2 accepts only the explicit flat integer and Boolean
records described below. The library can capture supported Portal traps and unwind its
ordinary live arenas before returning. This is not OS process isolation or
a guarantee against stack exhaustion, signals, malformed host pointers,
hostile code, unbounded execution, or arbitrary native failure. Use the
ordinary process boundary for untrusted programs. The supported target is
Linux x86-64 GNU with GCC or Clang and `nm`. No external dependencies are
installed automatically.


### Export plain records with ABI 2

A separate explicit manifest version supports caller-owned record arguments and
checked record results. For example:

```portal
pub record Reading { channel:u32; value:i64; valid:bool; }
pub fn echo(input:Reading)->result<Reading>{
 return ok<Reading>(input);
}
```

```json
{"abi":2,"prefix":"reading","exports":["echo"],"records":["Reading"]}
```

Use the same `portal native export` command. The generated header declares
`reading_record_Reading` and exposes a pointer-based checked function:

```c
reading_record_Reading input = {.m_channel=7,.m_value=42,.m_valid=1};
reading_record_Reading output = {0};
int status = reading_echo(&input, &output);
```

Record names must enumerate exactly the public record declarations in the
root module: up to 16 records and 16 members per record. Members are fixed
width signed/unsigned integers or Boolean bytes (0 or 1). Generated C11/C++11
layout assertions reject incompatible struct packing. Fields are copied
individually; no runtime record representation or ownership crosses the ABI.
Pass valid, correctly aligned caller-owned pointers, with output storage
separate from other inputs. On checked error, invalid shape, or a captured
trap the output fields remain unchanged. Successful output padding has no
specified value and must not be transmitted or compared as serialized data.

The ABI receipt lists the selected record names and hashes the exact generated
header and code. ABI 1 remains available with the original scalar/text
contracts and generated output. Nested records, strings, floats, enums,
opaque handles, callbacks and imported record declarations are outside ABI 2.
These are trusted native libraries, not a process isolation boundary.


### Link a static native archive

To link Portal code into an ordinary C or C++ application without a separate
Portal shared library, select the static output format:

```sh
portal native export quote.portal --manifest exports.json --out native-quote --format static --cc gcc
cc -std=c11 -I native-quote host.c native-quote/libquote.a -pthread -o host
```

The static output contains the position-independent archive `libquote.a`,
the same generated header and C, and a receipt identifying the single compiled
object member and its SHA-256. The same ABI 1 or ABI 2 manifest, status and
caller-owned buffer contracts apply. Use distinct symbol prefixes for separate
libraries in the same application. Link the archive after the consumer source
or object. The target is Linux x86-64 GNU with local `ar` and `nm`.

The archive can be linked into an application's own shared bridge; Python
ctypes loads that bridge, not the archive file directly. This does not request
a fully static libc executable. Without `--format static`, the original
shared library output and receipt remain unchanged.


### Export bounded record arrays with ABI 3

The explicit ABI 3 manifest uses the same public root flat, fixed-width record
declarations as ABI 2. It adds owned `vec<Record>` input arrays and checked
`result<vec<Record>>` outputs. For example:

```portal
pub record Sample { channel:u32; value:i64; valid:bool; }
pub fn echo(input:vec<Sample>)->result<vec<Sample>>{
 return ok<vec<Sample>>(input);
}
```

```json
{"abi":3,"prefix":"samples","exports":["echo"],"records":["Sample"]}
```

The generated C function receives a `const samples_record_Sample *` input
and its `size_t` count, then a caller-owned output array, its capacity and a
required-count pointer. Counts and capacities are each bounded to 8,192.
Pass valid aligned, nonoverlapping, stable caller-owned storage. Null input
or output pointers are permitted only for zero count or capacity; the
written pointer is required for an array result. Input Boolean bytes are 0/1.
Portal copies records into its arena-owned vector; it never exposes foreign
storage as a native vector. The output members are staged and copied only
after successful runtime cleanup.

Status 4 writes the required record count without changing output bytes.
Status 1 covers a checked result exceeding the bound; status 2 rejects
invalid argument shape, and status 3 captures a trap or staging allocation
failure. Other failures preserve both output and written count. A size
query runs the pure function; a retry runs it again, rather than retaining
its result. Padding is not serialized. ABI 1 and 2 remain available with
the previous contracts, for both shared and static output. Scalar arrays,
nested or reference records, floating fields, callbacks and external imports
are outside ABI 3.


### Compose nested records and finite scalar values with ABI 4

Use an explicit ABI 4 export manifest to expose ordinary numeric application
libraries to trusted C, C++, or another native host. Public root record
fields can be signed/unsigned fixed-width integers, Boolean bytes, finite
`f32`/ `f64`, or another earlier-declared public root record. The generated
host records retain the same nested shape, so a shared calibration or point
record can be assigned and reused directly in native code.

```portal
pub record Calibration { valid:bool; offset:f64; scale:f32; }
pub record Observation { channel:u16; calibration:Calibration; reading:f32; }
pub fn adjust(x:Observation)->result<Observation>{
 if !x.calibration.valid{return err<Observation>("disabled");}
 let reading:f32=try_f32_mul(x.reading,x.calibration.scale)?;
 return ok<Observation>(Observation(x.channel,x.calibration,reading));
}
```

```json
{"abi":4,"prefix":"sensor","exports":["adjust"],"records":["Calibration","Observation"]}
```

```sh
portal native export sensor.portal --manifest exports.json --out native-sensor
```

```c
#include "library.h"
sensor_record_Calibration c = {.m_valid=1,.m_offset=-0.25,.m_scale=1.5f};
sensor_record_Observation input = {.m_channel=7,.m_calibration=c,.m_reading=2.5f};
sensor_record_Observation output = {0};
int status = sensor_adjust(&input, &output);
```

A record must be explicitly named in the manifest, with up to sixteen public
root records, sixteen named members per record and 128 scalar leaves per
record. The manifest may list records in any order; the exported C declarations
follow dependency order. Include an empty `records` list for scalar-only
exports. Return checked `result<T>` for allowed scalar/text/record values or
bounded `result<vec<Record>>`. Vectors of supported records use the same
caller-owned pointer/count and capacity/written conventions as ABI 3 (maximum
8,192 records). Recursion, reference fields, nested vectors, enum/opaque
handles, native imports, arbitrary callbacks and new effects are not included.

Generated C11 and C++11 layout assertions verify native scalar width,
floating representation, member offsets, sizes and alignments on the existing
Linux x86-64 GNU target. The host supplies valid aligned, stable, nonoverlapping
storage. A nested floating NaN or infinity is an invalid host argument
(status 2), just like a Boolean outside 0/1. Every record-array input is
validated before invoking the library. Finite signed zeros and subnormals
can cross the boundary unchanged; the host must preserve the qualified
default floating environment (round-to-nearest-even, no flush-to-zero).
Application checked failures are status 1 and supported captured arithmetic
traps are status 3. For numeric and record outputs, supported error paths preserve output and
written count, except the documented capacity status 4 which reports required
count. Status 6 requires discarding outputs and quarantining the thread as
in the earlier profiles. Successful record publish copies fields only after
normal cleanup; record padding is
unspecified and never a wire encoding.

ABI 4 permits the previously available pure operations and the explicit
checked floating arithmetic, f32/f64 conversion (including explicit rounding) and sign-bit operations
listed in the existing [binary32 guide](FLOAT32.md). ABI 1, 2 and 3 continue
to produce their original flat layouts and headers. Static archives and
shared ELF libraries work with the same ABI status functions and ownership
contract. No broader platform support, arbitrary foreign execution, or native
process isolation is introduced.
