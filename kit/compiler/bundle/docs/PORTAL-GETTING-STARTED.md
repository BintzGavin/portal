# Portal source kit · 1.22.0-rc.108

Use a trusted source copy on the [supported host](SUPPORT.md). The examples use checked integers, typed JSON, local packages and Unicode. From the extracted kit use the outer README to install first. In an installed copy, set P to the absolute current/bin/portal path, then use Bash.

    set -e
    SDK=$(dirname "$(dirname "$(readlink -f "$P")")")
    W=$(mktemp -d)
    cp -R "$SDK/examples" "$W/work"
    cd "$W/work"
    "$P" compiler build gap.portal -o gap
    ./gap 91 107

Expect 16. The two arguments are nonnegative decimal readings. Invalid readings exit 1.

## Work with fixed-width integers

Unsuffixed integer constants remain i64. Use explicit suffixes for binary protocol fields and compact numeric records: `255u8`, `-128i8`, `0xFFFFu16`, or a full-width `18446744073709551615u64`. For example, create `widths.portal` in the workspace:

    fn main()->i64{
        let packet:result<u64>=parse_u64(arg(1));
        if !is_ok(packet){return 1;}
        let seq:u64=value(packet);
        let low:result<u8>=try_u8_from_u64(seq);
        print(u64_text(seq));print("\n");
        if is_ok(low){print(u8_text(value(low)));print("\n");}
        return 0;
    }

    "$P" compiler build widths.portal -o widths
    ./widths 18446744073709551615
    ./widths 255

The first run prints the full unsigned maximum, the second prints 255 twice. The conversion cannot silently narrow a larger number. Use [the fixed-width reference](NUMBERS.md#fixed-width-integers) for checked/wrapping operators, text conversion, exact types, and current limitations.

## Track maintenance from JSON

    cd "$W/work/meter"
    "$P" add ../interval --alias rules
    "$P" package-check
    "$P" api --from main.portal schedule::remaining --format text
    "$P" check --diagnostics json
    "$P" test --cases cases.json --keep-build
    .portal/bin/meter '{"unit":"pump","cycles":47,"interval":50}'

Expect five passing tests and `{"unit":"pump","remaining":3}`. The local package has a version, the lock records alias rules, and the caller uses schedule. Commit portal.lock.json and the entire .portal-vendor directory. Change the package version before updating with `"$P" update rules ../interval`. A check does not execute tests. Inspect [diagnostic spans](PROJECT-CHECK.md) against the checked revision.

## Shorten Unicode display names

    cd "$W/work/labels"
    "$P" add-stdlib unicode@15.1.0
    "$P" add-stdlib graphemes@15.1.0
    "$P" test --cases cases.json --keep-build
    .portal/bin/labels '🎨👩‍🔧a!'

Expect six passing tests and 🎨👩‍🔧a. The input is normalized to NFC and then shortened to three extended grapheme clusters. Use the [notice workflow](NOTICES.md) before transferring a binary or source artifact.

## Control flow

Use `else if` for ordered, mutually exclusive alternatives. Each condition is evaluated only if all previous alternatives were false. An optional final `else` handles the remaining cases.

    fn magnitude_class(value:i64)->i64{
     if value<0{return -1;}
     else if value==0{return 0;}
     else{return 1;}
    }

Use `continue;` within a `while` to skip the remaining statements and re-evaluate the loop condition. It targets the innermost loop, like `break;` targets the innermost loop's exit. Both release any arenas exited by the jump, leaving enclosing regions intact. Increment a manual loop counter before a continue that would otherwise skip its update. `continue` is a reserved keyword in this revision; rename any older identifier that uses that spelling.

### Counted ranges

Use `for i in range(start, end) { ... }` for an ascending, half-open integer range. The signed i64 bounds are evaluated left to right exactly once. The immutable local index starts at start; end is excluded. If start is greater than or equal to end, the body does not execute. There is no automatic descending range or custom step. The loop neither allocates a range vector nor shares its index with the enclosing scope.

    var sum:i64=0;
    for i in range(0,5){
     if i==2{continue;}
     sum=sum+i;
    }

The result is 8. Break and continue target the innermost loop and release exited arenas. The compiler lowers the construct into checked control flow with a private cursor; continue cannot skip its increment. `for` is now a reserved keyword; rename any older identifier with this spelling. The words in and range remain contextual in this form.

## Diagnose a call without scanning source

    "$P" assist --compact main.portal

For direct calls with a fixed checked signature, a type-mismatch or arity diagnostic can include a `call` object with the authored callee name, resolved parameter types and return type. For an argument mismatch, `argument` is the one-based position of the rejected argument. The byte span identifies the callee's final identifier token (not an argument expression); for example, in `text::trim_ascii(12)` the span identifies `trim_ascii`. Use this evidence to inspect or correct the call, rather than guessing from the surrounding statement. This metadata comes from a real compiler check and is not a proposed edit. Other expressions, generic/lowering-specific operations, and indirect calls may still produce only the existing general diagnostic. Resolved nominal types can contain compiler identities.

Generic inference failures in `portal assist --compact` include a versioned `generic` record explaining missing, conflicting, incompatible shape or arity. It lists declared type parameters and argument/return types, available actual argument types and first binding source argument. `unknown` means the type probe cannot determine a type, `notNeeded` means no generic parameter required it, and `unchecked` means no probe occurred before failure. The evidence retains nominal identity and shows readable callable/wrapper syntax when useful. No automatic fix is proposed. Grouped graph checks share only exact same source cause and complete matching evidence; truncated evidence remains separate. Existing generic language/ownership semantics are unchanged.

## Encode binary data for text protocols

Use `base64_encode(bytes)` to carry binary bytes in a JSON string, or `hex_encode(bytes)` to print a binary identifier. Their matching decoders return `result<str>` and reject invalid input without a partial result. See [binary byte encodings](TEXT.md#binary-byte-encodings) for the strict padding and alphabet rules.

## Call an HTTP API

Pin the optional local source package with `portal add-stdlib http@0.1.0`.
Use `use "pkg:http" as http;` and `http::fetch(url,timeout_ms,max_bytes)`
or `http::request` with method, headers and body. It returns an owned
`result<Response>` with status, raw response headers and exact body bytes.
The host must provide libcurl development headers/runtime and TLS trust for
this package; the SDK itself installs no system dependency. See
[HTTP(S) client](HTTP.md) for bounds, effects, verified TLS and ordinary/typed
monolithic scope. Existing graph-native preparation rules remain unchanged.

## Next steps

Read deployment settings with the [process environment lookup](ENVIRONMENT.md). For opaque identifiers and other nondeterministic bytes, use [OS entropy](ENTROPY.md).

[Export a library](PACKAGE.md) · [Source transport and C handoff](WORKFLOWS.md) · [Build options](BUILD.md) · [Cached full builds](CACHED-BUILD.md) · [Toolchain limits](SUPPORT.md)

Discover fixed compiler builtins without creating a project or importing a package:

    "$P" api --builtin db_open_mode --format text
    "$P" api --builtin --contains sqlite --format compact
    "$P" api --builtin --callables freeze_i64
    "$P" api --builtin parse_u64 --format text
    "$P" api --builtin try_u8_from_u64 --format text
    "$P" api --builtin wrap_add_u16 --format text
    "$P" api --builtin read_u64_le --format text
    "$P" api --builtin buffer_write_u64 --format text

The builtin inventory reports positional parameter types, return types, compiler source hashes and direct capability categories. It includes documented argument values where supplied. It intentionally omits generic and overloaded operations, generated helpers, literal-dependent syntax and package exports. Fixed-width parsers, text functions, conversions and wrapping functions are discoverable by their exact names. Literal suffixes and width-specific operators are language syntax and are not builtin inventory rows. An absent name does not establish that an operation is unavailable. An empty effect category is not proof of purity. For project declarations and package exports, retain the existing `api --project` and `api --stdlib` commands.

Selected intrinsic call forms such as `format`, `vec_new`, `ok`, `err` and `parallel_try_map` are discoverable by exact name when no fixed signature matches. Use `api --builtin --intrinsics` to list/search schematic forms directly. A version-2 intrinsic report has forms with inclusive [minimum,maximum] arity, examples, constraints and source provenance. Fixed successful lookups remain version 1. A listed form is not a comprehensive type or ownership check.

For a group of exact names, `api --builtin --batch NAME...` returns a version-3 report with one result for each name, in requested order, and explicit not-found, overloaded or ambiguous status. A partial lookup returns exit code 2 but retains found results. The batch accepts 1–32 distinct ASCII source identifiers (or builtin::NAME IDs), does not perform substring searches, and returns both fixed and special-call forms when available. Add `--intrinsics` to select only special forms.

    "$P" api --builtin --batch vec_new push length get format --format agent

Agent format gives concise signatures, arity, examples, direct capability categories and constraints without repeating source provenance/scope. Common constraints appear once as numbered notes. Request `--format compact` for the whole structured report including source hashes, or `--format text` for readable source locations. Existing single-name commands keep their prior version and output format.

Run `"$P" stdlib-versions` for the local catalog and `"$P" api --stdlib text --format text` for package signatures. See the short references for [text](TEXT.md), [Unicode](UNICODE.md), [numbers](NUMBERS.md), [math](MATH.md), [grouping](GROUPS.md), [sorting integers, floating point readings and text](ORDERING.md), [fields](FIELDS.md), [independent regular files](INPUTS.md), [local filesystem namespace](FILESYSTEM.md), [shared task context](TASK-CONTEXT.md) and [child processes](COMMUNICATE.md).

## Start a new project

    cd "$W/work"
    "$P" --edition graph-v1 new shipping
    cd shipping
    "$P" test
    "$P" run

Expect 42. The project file is `portal.json`, with `src/main.portal` and `tests/calc.portal`. Name local package descriptors `portal-package.json`. Commit the lock and vendored sources together. Keep the generated `.portal/` directory out of version control.

Older project descriptors select their original lock, vendor and build paths automatically. Both source suffixes are accepted. Keep the existing filenames and import paths together. Do not mix old and new project layouts in one directory. Use a new checkout when migrating. Rebuild binary plugins with this SDK.

For binary protocols, flag masks and checksum code, see [bitwise integer operators](NUMBERS.md#bitwise-integer-operators) and [full-range unsigned binary readers and writers](INPUTS.md#fixed-width-wire-values).
Integer constants may be decimal, hexadecimal, binary or octal; see [integer literals](NUMBERS.md#integer-literals).

For ordered work queues and breadth-first traversal, see [first-in, first-out queues](FIFO.md).

For appending one mutable vector to another, including checked self-append, see [append another mutable vector](VECTOR-EXTEND.md).

For logarithmic lookup by projected record keys, see [sorted collection search](SEARCH.md). For mutually exclusive outcomes with associated data, see [nominal payload enums](PAYLOAD-ENUMS.md).

For compact finite floating-point measurements and native four-byte vectors, see [native binary32 floating-point values](FLOAT32.md). Discover `parse_f32`, `try_f32_mul` or `round_f64_to_f32` using `"$P" api --builtin NAME --format text`.


For concatenating byte strings, see [nested immutable concatenation](FIELDS.md#nested-concatenation). Nested builtin calls with audited leaves can avoid intermediate copies; use a buffer for repeated incremental assembly.


For trusted installed libraries in a monolithic graph-v1 program, see [optional prepared shared libraries](WORKFLOWS.md#optional-prepared-shared-libraries). This route requires installed GCC; static preparation remains the default, and general Clang support does not extend to shared preparation.

## Outgoing source dependency slices

Use `portal callers --outgoing total --module src/inventory.portal --depth 2 --format compact` for a revision-bound lexical dependency slice. Each node carries exact source declaration byte ranges, file SHA and roots; each edge carries source call/reference sites. Add `--include-source` for exact declaration bodies within a bounded preview. Local callable invocations are listed as boundaries, not inferred dynamic targets; the report does not establish runtime reachability, effects or native type-check success. Depth controls source dependency selection, frontier counts omitted targets; bounds and any truncation are explicit. Existing incoming callers and batch modes are unchanged.

## Discover checked JSON contracts

Inspect actual checked typed JSON document shapes with `portal api --json-contracts --project . --format compact` and optionally `--module src/main.portal` for one exact manifest root. `contracts[].schema` is a standalone JSON Schema structural projection and `operations` names the observed typed JSON read/write operations; x-portal-* annotations retain nominal identities, exact decimal integer bounds and presence/storage semantics. This does not replace the native decoder or prove a runtime endpoint exists. Native lexical token/duplicate-key, UTF-8, finite conversion and resource limits remain stricter. No data sample is read or program executed.

For repeated multi-root reports, `--format agent` optionally emits `portal-json-contracts-agent-1`, an indexed, lossless packet. Each root references entries in `files` and `contracts`, and each contract references `schemaNodes`. Within a schema node, property values, `items`, and `anyOf` entries are packet-local indices. Expand those references before using a standard JSON Schema validator. `schemaDigest` hashes the reconstructed schema and `reportDigest` hashes the complete reconstructed report; both use SHA-256 over UTF-8 sorted-key compact JSON with ASCII escapes, no trailing newline, and exact integer values. Use a lossless integer parser for 64-bit bounds, not ordinary JavaScript numbers. Compact remains the default, and small or transport-compressed packets may be larger in agent format.

### Checked operations that return no success value

Use a named function returning `result<void>` for validation, persistence or command steps that succeed without producing data. `ok<void>()` takes no argument; `err<void>(message)` carries an error. `is_ok(r)` and `error(r)` inspect the result. Standalone `verify(input)?;` propagates failure out of the current result-returning function and runs existing deferred cleanup; success continues to the next statement. There is no success payload to bind or extract with `value`.

```portal
fn verify(n:i64)->result<void> {
  if n<0 { return err<void>("negative"); }
  return ok<void>();
}
fn process(n:i64)->result<i64> {
  verify(n)?;
  return ok<i64>(n*2);
}
```

This works for direct named functions in ordinary, typed and graph programs. First-class callable results of this type, `void` generic arguments, native FFI/export, and using a void expression as a value are unsupported. Existing payload-bearing results preserve their representation and behavior. Existing structured faults can propagate through `?`, without changing their code or error ownership.


### Run a seeded native property test

Use the explicit typed named-test workflow with your existing project and a
named-tests.json manifest such as `{"version":1,"modules":["properties.portal"]}`.
A named test may take one signed 64-bit seed and return a native exit status:

```portal
pub fn test_roundtrip(seed:i64)->i64 {
  let n:i64=seed%65536;
  if value(parse_i64(i64_text(n)))!=n{return 1;}
  return 0;
}
```

```sh
portal --callables test --named named-tests.json --seeds 32
portal --callables test --named named-tests.json --seeds 128:16 --filter '*test_roundtrip'
portal --callables test --named named-tests.json --replay TOKEN
```

The seed range is inclusive start, exclusive end; COUNT alone starts at zero.
Seeds are nonnegative i64 values, with at most 4096 total test processes per
seeded request. In seeded mode selected zero-argument legacy named tests run
once. All selected modules compile from separate verified source snapshots before any
test executes; the retained binaries are checked before execution. Each seeded case
starts a fresh native process with a fresh empty
working directory, existing timeout and exact empty-output/exit-zero contract.
The test authors its own deterministic inputs; use bounded arithmetic for
large seeds. No built-in random generator, VM, automatic shrinking or
filesystem sandbox is supplied. The named pilot excludes native configuration,
graph mode, retained builds and fixture arguments.

On a failed seeded native case the runner prints a `pt1_` replay token binding
the source snapshot, qualified test name and seed. Copy that token to re-run
exactly that test on the unchanged project. On changed source, explicitly use
`--seeds SEED:1 --filter QUALIFIED_NAME` instead. A token is not a signed proof,
compiler/environment fingerprint or a guarantee that an externally stateful
test behaves deterministically.

### Observe an actual native run

Use [native function-entry observations](OBSERVE.md) with an explicit case manifest to see which authored named concrete functions entered, bound to the exact source and compiler SDK.
