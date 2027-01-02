# Native binary32 floating-point values

Use `f32` when the native four-byte IEEE-754 binary32 representation and its precision are appropriate, such as calibration, signals and compact measurement vectors. Existing decimal float literals without a suffix still have type `f64` (binary64). There is no implicit promotion or narrowing between numeric types.

## Literals, arithmetic and comparisons

Give a decimal binary32 literal the explicit suffix `f32`, e.g. `1f32`, `0.125f32` or `1e-3f32`. A leading minus works as ordinary unary negation; `-0f32` retains its sign. Use decimal digits with an optional fractional part and exponent, no radix prefix or numeric separators. At most 4096 characters are accepted in an authored f32 literal. The compiler rounds its exact decimal mathematical value directly to binary32, nearest with ties to even, without an intermediate binary64 conversion. A literal rounding to a nonfinite value is a compile error. Subnormal values and underflow to signed zero are allowed.

    fn main()->i64{
        let input:result<f32>=parse_f32("1.25");
        if !is_ok(input){return 1;}
        let corrected:f32=value(input)*1.5f32+0.125f32;
        let measurements:vec<f32>=vec_new<f32>();
        push(measurements,corrected);
        print(f32_text(get(measurements,0)));print("\n");
        return 0;
    }

This prints `2`. Both operands of arithmetic or comparison must be f32. Addition, subtraction, multiplication, division and unary negation are supported. Comparisons return bool; arithmetic returns f32. Every operation rounds separately at binary32 precision (no automatic multiply-add fusion). The runtime rejects a nonfinite result and a zero divisor, including negative zero. The binary32 maximum is approximately 3.40282347e38; ordinary underflow, subnormals and signed zero follow the finite IEEE representation. NaN and infinity are not language values. No floating remainder, bitwise operators or unsigned-style wrapping operations are introduced for f32.

Ordinary `+`, `-`, `*`, `/` trap on their domain errors. For recoverable input-dependent calculations, use `try_f32_add(a,b)`, `try_f32_sub(a,b)`, `try_f32_mul(a,b)` or `try_f32_div(a,b)` and check the returned `result<f32>`. Errors are `nonfinite f32 result` or `f32 division by zero`. The finite runtime operations use native C float with a compile-time check of binary32 size, radix, mantissa, exponent and native-width evaluation; the qualified host's default rounding is nearest-even. Trusted native code must not change the floating-point environment.

## Parsing, text and sign

- `parse_f32(text)->result<f32>` accepts the existing decimal floating grammar: optional minus, an integer digit sequence with no redundant leading zeros, optional fractional digits after a dot, and optional e/E exponent with optional sign. No whitespace, leading plus, NaN/Infinity, hex or separators. It rounds directly from text with the native float parser, not through f64. Overflow is an error; subnormals and signed underflow to zero are accepted. Runtime parsing is subject to the existing startup C locale and round-to-nearest environment.
- `f32_text(value)->str` renders up to nine significant decimal digits, enough to round-trip a finite binary32 using that parser. It may use an exponent and preserves negative zero. Print with `print(f32_text(value))`. Direct f32 formatting fields are not supplied here; pass the converted string to `format("{}",f32_text(value))`.
- `f32_signbit(value)->bool` reports the sign bit, including the distinction between 0f32 and -0f32. Those zeros compare equal numerically.

## Explicit conversions

Conversions return typed results, respecting the existing exact conversion convention for integer/f64 values. They do not silently round, truncate, reinterpret bits or saturate.

| Operation | Meaning |
| --- | --- |
| `f32_to_f64(x)` / `try_f64_from_f32(x)` | Exact widening; always succeeds for a finite f32 |
| `f64_to_f32(x)` / `try_f32_from_f64(x)` | Exact narrowing; fails if the value is not exactly representable as finite f32 |
| `round_f64_to_f32(x)` | Explicitly round a finite f64 to nearest-even f32; rejects a result which would be nonfinite |
| `i64_to_f32(x)` / `try_f32_from_i64(x)` | Exact integer conversion; rejects integers needing more precision than binary32 offers |
| `f32_to_i64(x)` / `try_i64_from_f32(x)` | Succeeds only on an integral value in signed i64 range |

The same exact conversions are available for all seven [fixed-width integer types](NUMBERS.md#fixed-width-integers) via `try_f32_from_T` and `try_T_from_f32` where T is an integer type name, including u64. Floating-to-integer conversion checks mathematical range before native integer conversion; e.g. `try_u8_from_f32(-1f32)` and `try_u8_from_f32(1.5f32)` fail. IEEE zero has no negative integer counterpart: converting -0f32 to an integer yields zero.

    let exact:result<f32>=f64_to_f32(0.125);
    let inexact:result<f32>=f64_to_f32(0.1);
    let rounded:result<f32>=round_f64_to_f32(0.1);
    let count:result<f32>=try_f32_from_u64(16777217u64);

The first and third succeed; the second and fourth fail. Rounding is deliberate. There is no separate rounded integer-to-f32 function in this revision.

## Native storage and integration limits

Native variables, record fields, vectors, string-key maps, scalar or record result payloads and ordinary generic functions may use f32. A vector's f32 payload uses four bytes per element instead of the eight for f64 before container overhead. Records follow natural C alignment and padding rather than a packed wire layout. The qualified trusted direct local C bridge checks exact `float` fields/parameters/results and refuses nonfinite C scalar or record field results, including owned-byte metadata fields; it is not a raw memory or cross-version binary ABI. See [local C handoff](WORKFLOWS.md#fixed-width-local-c-handoff).

This slice is qualified for ordinary and graph-v1 monolithic builds, ordinary functions in the typed compiler, and an exercised graph incremental two-module path plus full cached builds. Local typed and graph-v1 callable signatures and immutable plain-value captures containing f32 now follow the [native-width callable contract](FRONTEND.md#native-width-local-callable-values). Native-bound and retained callback extensions remain refused. Native numeric/POD named workers admit f32 under the [structured worker contract](TASK-CONTEXT.md#native-width-numeric-workers); width-bearing reference and wrapper payloads and read-worker extensions remain excluded. Local typed JSON supports finite f32 scalars, plain records, optional and frozen-array payloads and ordinary vector array operations. Local `f32?` and `f32[]` values can use the existing three-state field operations and immutable packed-array operations, including arena returns of admissible plain records. `result<vec<f32>>` now supports ordinary local ownership, including returning a vector from an arena. `vec_filled<f32>(count, value)` returns that result type; negative count or allocation-size overflow returns an error. Width-containing record-vector ownership follows the plain-data contract in NUMBERS.md; optional/frozen wrapper members remain excluded. Existing sort/math/package operations, formatting fields, database bind/column and binary wire functions retain their prior supported types. Explicit finite IEEE binary32 and binary64 wire readers/writers are available; a C struct still is not an on-disk format. General prepared native signatures, callbacks, additional retained-session/dist modes and other hosts remain separately unqualified. Use f64 explicitly for binary64 math and precision when appropriate.

Discover `parse_f32`, `f32_text`, `try_f32_mul`, `f64_to_f32`, `round_f64_to_f32`, and the exact conversion names with `portal api --builtin NAME --format text`; suffixes and ordinary operators are language syntax, not inventory entries.


## Finite binary32 JSON

Use `json_decode<f32>(text)` and `json_encode<f32>(value)`, or specify an admissible typed record, optional field or frozen array containing f32. Decoding requires a valid JSON numeric token and uses the existing finite binary32 decimal parser directly, under the same qualified rounding and locale rules as `parse_f32`. In particular, it does not parse as f64 then narrow. A token rounding outside the finite binary32 range is a recoverable JSON error; subnormals and signed underflow to zero are valid. Encoding uses enough significant decimal digits to round-trip the binary32 value, including its negative zero; the original textual spelling or arbitrary precision is not preserved.

```portal
record Calibration { gain:f32?; samples:f32[]; }
fn main()->i64 {
    let r:result<Calibration>=json_decode<Calibration>(read_file(arg(1)));
    if !is_ok(r) { print(error(r)); return 2; }
    print(value(json_encode<Calibration>(value(r))));
    return 0;
}
```

For input `{"gain":-0,"samples":[0.1,1.0000000596046447753906250000000000000001]}` the output encodes the finite values so direct binary32 decoding recovers identical values and sign. A consumer using another numeric representation or a generic JSON reserializer need not preserve binary32 rounding or the sign of zero. Existing integer fields retain exact integer-token semantics. The existing JSON grammar, size, schema depth, field state, vector append atomicity and ownership rules remain unchanged. No worker, callable or external C ABI expansion is introduced.


## Explicit finite floating-point wire values

Read IEEE binary32 or binary64 at an explicit byte offset with `read_f32_le(bytes, offset)`, `read_f32_be(bytes, offset)`, `read_f64_le(bytes, offset)` and `read_f64_be(bytes, offset)`. These return `result<f32>` or `result<f64>`. Bounds are checked prior to access, and NaN or infinity encodings return an error before being treated as a floating value. Finite values, subnormals and signed zero retain their exact bits.

`buffer_write_f32(buffer, value, big_endian)` appends exactly four bytes, and `buffer_write_f64(buffer, value, big_endian)` appends eight; the successful `result<i64>` is that byte count. Pass true for big-endian and false for little-endian. Nonfinite input is refused before buffer mutation; existing allocation failure behavior remains. No packed struct, native unaligned read, numerical conversion or text formatting is involved.

```portal
fn main()->i64 {
    let v:result<f32>=read_f32_le(read_file(arg(1)),0);
    if !is_ok(v) { print(error(v)); return 2; }
    let out:buffer=buffer_new();
    let n:result<i64>=buffer_write_f32(out,value(v),true);
    if !is_ok(n) { print(error(n)); return 3; }
    print(buffer_value(out));return 0;
}
```

Existing local declarations take precedence over these contextual names; an unshadowed call selects the wire intrinsic. Use explicit format schema and byte offsets. This is a checked local binary codec for qualified IEEE native layouts, not arbitrary native memory access, NaN transport or a new worker/callable/foreign ABI.
