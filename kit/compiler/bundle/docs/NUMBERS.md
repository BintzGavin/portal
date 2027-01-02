# Fixed-scale text and checked formatting

    let cents:result<i64>=parse_fixed("-12.345",2);
    let text:str=value(fixed_text(value(cents),2));
    print(format("item {:04} | {}\n",7,text));

This prints `item 0007 | -12.35`. Production callers should check is_ok, match the result or propagate it with ? before extracting values.

* parse_fixed(text, places) returns result<i64>. It parses a signed decimal into scaled integer units with one rounding step. The input has an optional ASCII plus or minus sign, one or more digits and an optional dot followed by at least one digit. Leading zeros are accepted. No exponent, whitespace, separator or locale conversion. Extra digits round to nearest, ties away from zero. All bytes must belong to the grammar. Negative zero becomes zero. Scales 0 through 18 are supported. A malformed value, invalid scale or a rounded result outside signed i64 returns an error.
* fixed_text(units, places) returns result<str> with the same scale range and exactly that many fractional digits. Zero places omits the dot. No floating-point conversion is involved. Units are ordinary signed integers. Callers track scale and currency and choose a rounding policy appropriate to their domain.
* round(f64) returns a signed integer nearest to the represented binary64 value. Ties go away from zero. A result outside i64 traps. Use try_round(f64) for result<i64> instead. Parsing and multiplying a binary float can change a decimal tie. For example 0.5005 times 1000 rounds to 500 in binary64 here. parse_fixed("0.5005",3) produces 501.
* format requires a literal template. Use {} for str, all eight integer types (i64, i8/i16/i32, u8/u16/u32/u64), bool or f64 with its existing f64_text behavior. Use {:02} and similar for integer zero padding to a minimum total width of 1 through 1024, including any signed minus sign. Values already wider than the minimum are not truncated. Unsigned values use their full decimal magnitude; they are not converted through signed i64. Padding remains invalid for str, bool and f64. Double braces produce literal braces. Up to 64 fields. Invalid templates, field counts and types are compile errors. Values are evaluated once in source order. String bytes, including embedded NUL, pass through unchanged. The result uses ordinary immutable region storage. Use a short arena in streaming loops.

Available in the ordinary, typed and graph-v1 compilers. Local declarations retain their names. No new worker permissions, automatic locale handling, printf directives, decimal arithmetic type or dynamic template interpreter. Compiler changes leave existing resource and incremental restrictions in place. Use a full build for stdin streams.

## Bitwise integer operators

Use `&` (AND), `|` (OR), `^` (XOR), and unary `~` (NOT) on integer bit patterns. Operands of a binary operation must have the same integer type; the result has that type. There is no implicit conversion between integer types or from bool or f64. Operations evaluate operands left to right, once.

`a << n` shifts the width-specific bit pattern left, discards high bits, and fills the low bits with zero. It intentionally wraps the bit pattern; ordinary arithmetic remains checked. `a >> n` copies the sign bit for signed types and fills with zero for unsigned types. Both operands must be the same integer type and both shift counts must be between 0 and width minus 1 inclusive; invalid counts trap. For example, `1 << 63` is the minimum i64, `-1 >> 63` is -1, and `128u8 << 1u8` is 0u8.

Binding, strongest first: unary operators; multiplication/division/modulo; addition/subtraction; shifts; AND; XOR; OR; ordered comparisons; equality; logical AND; logical OR. Binary operators at the same level associate left to right. Unlike C, `flags & mask != 0` means `(flags & mask) != 0`. Shift characters must be adjacent. Nested type arguments such as `result<vec<i64>>` still work.

    let mask:i64=(1 << 4) | (1 << 7);
    let active:bool=mask & (1 << 7) != 0;

These operations are available in ordinary, graph-v1 and typed compilation. Native lowering has explicit signed-pattern conversion and unsigned shifts rather than relying on implementation-defined signed C behavior. The repository's independent CRC32 example and native oracle tests cover binary file processing, signed extremes, precedence, short circuiting and invalid shift counts.

## Integer literals

Unsuffixed integer literals are signed i64 values with decimal, hexadecimal (`0x`), binary (`0b`) or octal (`0o`) spelling. Radix prefixes also accept uppercase letters. Single underscores may separate two valid radix digits, such as `0xFF_FF`, `0b1100_0010`, `0o755` or `1_000_000`. They cannot lead, trail or repeat. Numeric separators are not supported in floating-point literals.

Unsuffixed integer spelling forms share the same signed range; `0x7FFF_FFFF_FFFF_FFFF` is the largest i64 value, and `-0x8000_0000_0000_0000` is the smallest. A positive literal larger than that maximum is a compile error, not a reinterpretation of an unsigned bit pattern. For an unsuffixed all-ones bit pattern, use `~0`. No radix form changes the behavior of checked arithmetic.

The seven additional integer types use explicit suffixes and the same radix and separator grammar; see [fixed-width integers](#fixed-width-integers). An unsuffixed spelling is never silently inferred as another width. The compiler normalizes integer tokens to their mathematical value before native lowering. The [PNG header example](https://github.com/BintzGavin/portal/tree/main/examples/png-header) uses hex constants and masks to inspect binary format headers and validate the IHDR checksum.


## Fixed-width integers

For binary protocols, compact counters and numeric interoperability, use the following seven native integer types. Existing `i64` and binary64 `f64` are unchanged. Native binary32 is documented in [FLOAT32.md](FLOAT32.md); no implicit numeric promotion is introduced.

| Type | Range |
| --- | --- |
| `i8` | -128 through 127 |
| `i16` | -32,768 through 32,767 |
| `i32` | -2,147,483,648 through 2,147,483,647 |
| `u8` | 0 through 255 |
| `u16` | 0 through 65,535 |
| `u32` | 0 through 4,294,967,295 |
| `u64` | 0 through 18,446,744,073,709,551,615 |

Use an explicit suffix, such as `255u8`, `-128i8`, `0xFF_FFu16`, or `18446744073709551615u64`. An out-of-range suffixed literal is a compile error. Signed minimum literals use a leading minus; `-128i8` is valid but positive `128i8` is not. Unsuffixed constants remain i64, including in typed initializers. `let x:u8=1;` is rejected; write `let x:u8=1u8;`. Width suffixes do not include i64, and an i64 literal remains unsuffixed.

    fn main()->i64 {
        let flags:u8=0b1010_0101u8;
        let next:u8=flags | 0x10u8;
        let serial:u64=18446744073709551615u64;
        let reading:result<i16>=parse_i16("-120");
        if !is_ok(reading){return 1;}
        print(u8_text(next));print(" ");
        print(i16_text(value(reading)));print(" ");
        print(u64_text(serial));print("\n");
        return 0;
    }

This prints `181 -120 18446744073709551615`.

### Arithmetic and comparisons

Same-width operands are required for arithmetic, ordered and equality comparison, and bitwise operations. Comparisons return bool; arithmetic and bitwise operations return that width. The operators `+`, `-`, and `*` trap on overflow, including unsigned underflow. Division truncates toward zero and remainder follows the numerator's sign for signed values. Division and remainder trap on zero; signed minimum divided or reduced modulo -1 also traps. Unary minus accepts signed widths and traps at the minimum; unsigned unary minus is not supported. For shifts and precedence see [bitwise integer operators](#bitwise-integer-operators).

Deliberate modulo-width arithmetic uses `wrap_add_T(a,b)`, `wrap_sub_T(a,b)` and `wrap_mul_T(a,b)`, where T is the literal type name (e.g. `wrap_add_u8(255u8,1u8)` returns 0u8; `wrap_add_i8(127i8,1i8)` returns -128i8). These are separate from ordinary checked operators. No implicit wrapping conversions, global wrapping mode, wrapping division, or new recoverable arithmetic operators for these widths are supplied. The existing `try_i64_*` operations remain i64-only.

### Explicit conversion, parsing and text

* `try_DEST_from_SRC(value)` returns `result<DEST>`, where DEST and SRC are one of the seven fixed-width integer types or i64 (except i64 to itself). It succeeds only when the mathematical value is representable in DEST; a failed conversion does not wrap, saturate, or reinterpret bits. Example: `try_u8_from_u64(256u64)` fails, and `try_i32_from_i8(-128i8)` succeeds.
* `try_T(value)` is a shorthand for checked conversion from i64 to T; `try_T_i64(value)` is checked conversion from T to i64. For example, `try_u64_i64(18446744073709551615u64)` fails. No float or bool conversions are added.
* `parse_T(text)` returns `result<T>` from decimal text. The seven parsers accept ASCII digits only, with an optional leading plus or minus for signed widths; unsigned widths accept digits without either sign. They accept leading zeros but not whitespace, separators, exponents, radix prefixes or empty text. Out-of-range and malformed inputs return an error. `parse_u64("18446744073709551615")` is valid.
* `T_text(value)` returns an owned decimal `str` without floating-point conversion. Print with `print(u64_text(value))` or `print(format("{}",value))`. Fixed-width values are also accepted by sign-aware integer padding, e.g. `format("{:04}",-7i8)` produces `-007`, and `format("{}",18446744073709551615u64)` produces the full unsigned maximum. Do not pass a width value directly to `print_i64` or `buffer_write_int`; those operations retain their previous supported argument types. Use `buffer_write_u64` and `read_u64_le/be` for full-range unsigned binary fields, with an explicit checked conversion to u64 for narrower unsigned widths. See [fixed-width wire values](INPUTS.md#fixed-width-wire-values).

Direct nested uses such as `buffer_append(out,u64_text(serial))`, `print(i16_text(delta))` and `len(u32_text(sequence))` may avoid allocating an intermediate owned string. The compiler uses temporary caller-owned decimal storage only at audited synchronous, non-retaining built-ins. Stored, returned, sliced, aggregate-inserted and user/native-call argument strings retain ordinary ownership. This optimization changes neither decimal bytes nor evaluation order, and never narrows unsigned magnitudes through signed i64.

Use `is_ok`, `?` in a compatible result-returning function, or the existing checked result handling before extracting any successful value. Conversion and parser errors use `integer range or format`.

### Native storage and scope

Ordinary native scalar variables, record fields, vectors, string-key maps, plain scalar or record results, and ordinary generic functions may use the seven types. The native C lowering uses matching int8_t through int32_t and uint8_t through uint64_t types. Native record layout follows C alignment/padding; a native record is not a packed on-disk protocol. [Regular file and binary input](INPUTS.md#fixed-width-wire-values) describes explicit wire encoding. The trusted synchronous [local C ABI](WORKFLOWS.md#fixed-width-local-c-handoff) admits matching exact native types in the qualified direct compiler path.

Ordinary and graph-v1 full and incremental partitions support these types. The shared width helper header participates in the native object cache fingerprint; installed SDK drift is still rejected by exact cached-build and resident-session guards. One-shot full `test --keep-build` and `cached-build` are separately exercised on a two-module fixed-width program. Typed compilation can compile ordinary functions/records/vectors with these types. Local typed and graph-v1 callable signatures and immutable plain numeric-record captures now support these widths; see [native-width local callable values](FRONTEND.md#native-width-local-callable-values). Native-bound, retained and reference/owned collection callback extensions remain excluded. Named numeric/POD worker inputs, results and shared contexts now admit these types under the [structured worker contract](TASK-CONTEXT.md#native-width-numeric-workers). Width-bearing reference/wrapper payloads and read-worker extensions remain excluded. Local typed JSON codecs support the fixed-width integer scalar types, optional/frozen-array fields and admissible nested records. Finite f32 also supports the local typed JSON codecs, using direct binary32 decimal parsing rather than a binary64 intermediate. Scalar fixed-width `result<vec<T>>` now supports local ownership across an arena, including `vec_filled<T>(count, value)`; negative count or allocation-size overflow is an error. The same vector-result ownership and filling support extends to nominal enum elements and f32. Plain-data nominal record vectors, including fixed-width members, also support checked local result ownership as described below. Width-bearing record vectors with optional or frozen-array wrapper members remain excluded. Native `sort` accepts the native numeric widths and stable literal-field ordering of plain records (see [ordering vectors](ORDERING.md)); legacy binary APIs retain their prior element/argument sets; `format` now accepts the seven fixed-width integer types, while `print_i64` and `buffer_write_int` retain their existing argument types. Do not assume new prepared native binding or callback support, C distribution, or additional cache/retention configurations beyond the individually exercised paths without a separate qualification of that path.

## Recoverable signed integer arithmetic

Ordinary signed `i64` arithmetic traps on overflow or invalid division. For an input-dependent calculation that should return an error instead, use `try_i64_add(a,b)`, `try_i64_sub(a,b)`, `try_i64_mul(a,b)`, `try_i64_div(a,b)`, `try_i64_mod(a,b)` or `try_i64_neg(a)`. Each returns `result<i64>`; arguments are signed integers and evaluated once in source order.

    fn line_total(quantity:i64, unit_price:i64)->result<i64> {
        return try_i64_mul(quantity,unit_price);
    }

Addition, subtraction, multiplication and negation reject any mathematical result outside the signed range. Division truncates toward zero; the remainder follows the numerator's sign. Both reject a zero divisor and the minimum integer divided by -1, matching the existing trapping operators. Error text is `i64 overflow`, `i64 division by zero` or `i64 modulo by zero`. Use `is_ok`, result matching, or propagation rather than extracting a failed result. No heap allocation or floating-point conversion is needed by these primitives.

Available in ordinary, graph-v1 and typed compilation. These existing i64 operations do not replace trapping operators. Explicit wrapping for the seven fixed widths is described above.

## Native integer-key maps

Use `map_i64_i64()` for a region-owned dictionary whose keys and values are signed 64-bit integers. It does not convert numeric identifiers to strings. Every i64 key, including zero, the signed minimum and maximum, is valid.

    let ids:map_i64_i64=map_i64_i64();
    imap_store(ids,42,9);
    let found:result<i64>=imap_find(ids,42);

* `imap_store(map,key,value)` inserts or replaces. `imap_add(map,key,value)` returns true only on insertion and leaves an existing value unchanged.
* `imap_find(map,key)` returns `result<i64>`; absence produces `map key missing`. `imap_get(map,key,default)` returns the value or the provided default.
* `imap_erase(map,key)` returns whether an entry was removed. `imap_length(map)` returns its count.
* `imap_keys(map)` returns a fresh `vec_i64` of all current keys in ascending signed order. Later map mutations do not change that vector.

Operations evaluate inputs once in source order. The table grows at a bounded load factor and uses a separate occupancy byte per slot; deletion preserves linear-probe reachability. Values and keys need no individually allocated string storage. Region cleanup releases the table and its storage, and mutations in a nested arena retain entries in the map owner's region. As with other mutable collections, do not let an inner-arena map escape to an outer binding. This is a scalar integer-key dictionary, not a new generic arbitrary-key map type or a concurrent hash table. The existing string-key maps are unchanged.

Available in ordinary, graph-v1 and typed compilation. See the repository's numeric-counters example for file-backed aggregation.

## Native integer-key typed maps

Use `map<i64,V>` and `map_new<i64,V>()` for a signed native integer key and any plain scalar, string, enum or admissible record value accepted by ordinary typed maps. The established `map<V>` and `map_new<V>()` remain string-key shorthand; the explicit `map<str,V>` and `map_new<str,V>()` spell the same type and constructor. Only concrete `str` and `i64` keys are supported here; no arbitrary key type parameters, float/other numeric keys, callbacks or unchecked narrowing.

    record Asset { label:str; count:i64; }
    fn main()->i64{
        let assets:map<i64,Asset>=map_new<i64,Asset>();
        map_store(assets,42,Asset("sensor",7));
        let found:result<Asset>=map_find(assets,42);
        if !is_ok(found){return 1;}
        print(value(found).label);
        return 0;
    }

Use the same `map_store`, `map_add`, `map_find`, `map_erase`, `map_length` and `map_accumulate` semantics. `map_keys` returns a fresh `vec<i64>` sorted by signed key value instead of a string vector. Zero, negative keys and both i64 extrema are valid. The legacy scalar `map_i64_i64` and `imap_*` API remains unchanged. `map_range_keys(m,low,high)` also accepts signed i64 bounds and returns a fresh `vec<i64>` in ascending signed order for the half-open interval [low,high). Empty or reversed bounds return an empty vector. An optional lazy sorted key index is built only for map types using range queries. Insertions and removals invalidate it; value replacements preserve it. Repeated queries search the index in logarithmic time plus output size, while the first query after a membership change scans and sorts live keys. The index retains peak key capacity in its owning region; returned vectors are independent of subsequent changes. The upper bound is exclusive even at INT64_MAX; use map_keys when a complete export including that key is required. Both typed map kinds retain owning key/value and lexical arena rules; no raw entry pointers or new cross-ABI layout guarantees.

The native integer-key map uses the existing deterministic integer hash and bounded-load open addressing, with generic value payload cells and a separate occupancy byte per slot. Expected lookup/insert costs are amortized constant under ordinary key distributions, not guaranteed against chosen colliding keys; deletion preserves probe reachability, and sorted key export copies and sorts all live keys. Storing large values in a table can consume more space than a compact native index plus separate dense vectors. This is a convenience and native representation feature, not a promise of faster code. Ordinary, typed and graph-v1 native Linux GNU builds and ordinary/graph incremental paths are the tested scope. Named worker, live policy, local C signatures and map escape from an inner arena are outside this slice. No arbitrary hash/ordering interface, concurrent map or nested mutable collection support is added. The native compiler now recognizes eligible owning integer-map reader paths in its existing conservative iteration lifetime pass, so a read followed by replacement can release the old payload after the proven block. Whole-block escape checks still refuse outer reference assignments, reference returns and unclassified effects. Explicit arenas remain available. This does not automatically shorten all loops or reads.


For four-byte floating-point measurements, native storage, conversion, finite arithmetic and precision rules, see [native binary32 floating-point values](FLOAT32.md).

### Return an owned map

A function can return a checked string-key or integer-key map from a nested arena to its caller:

```portal
record Entry { label:str; count:i64; }
fn load()->result<map<Entry>> {
    arena {
        let entries:map<Entry>=map_new<Entry>();
        map_store(entries,"primary",Entry("sensor",7));
        return ok<map<Entry>>(entries);
    }
}
fn main()->i64 {
    let entries:map<Entry>=value(load());
    print(value(map_find(entries,"primary")).label);
    return 0;
}
```

The checked return copies a map owned by a child arena into the destination arena before that child is released. Keys and admissible values are retained correctly; a map that already belongs to the caller or its ancestor preserves its identity. This supports the existing concrete map key and value types in ordinary, typed and graph-v1 builds. It does not permit arbitrary raw map escape, nested mutable collection payloads, FFI or concurrent map sharing.

### Local scalar vector results

A binary reader may allocate its typed vector in an arena and return it to the caller without manual copying. The caller may check `is_ok`, read or mutate the returned vector and retain its ordinary alias identity. The result remains an ordinary Portal value, not a C wire layout or callback/worker ABI. For example:

```portal
fn samples(n:i64)->result<vec<u16>> {
    arena {
        let values:vec<u16>=vec_filled<u16>(n, 0u16)?;
        return ok<vec<u16>>(values);
    }
}
fn main()->i64 {
    let values:vec<u16>=value(samples(3));
    set(values, 1, 65535u16);
    print(u16_text(get(values, 1)));
    return 0;
}
```


### Exact fixed-width integers in typed JSON

Use `json_decode<T>(text)` and `json_encode<T>(value)` for a native fixed-width integer scalar or a plain record containing those fields. `json_append<T>(text, vector)` parses an ordinary JSON array into the caller's mutable vector only after the full array is valid; `json_encode_array<T>(vector)` writes the array. The existing size, nesting, duplicate/unknown/missing-field, UTF-8, ownership and error-path rules remain unchanged.

```portal
record Sensor { sequence:u64; port:u16; offset:i16; }
fn main()->i64 {
    let r:result<Sensor>=json_decode<Sensor>(read_file(arg(1)));
    if !is_ok(r) { print(error(r)); return 2; }
    let out:result<str>=json_encode<Sensor>(value(r));
    if !is_ok(out) { print(error(out)); return 3; }
    print(value(out)); return 0;
}
```

For input `{"sequence":18446744073709551615,"port":65535,"offset":-32768}` the output preserves all three integers exactly. This codec requires decimal JSON integer tokens, not quoted strings, decimal fractions, exponents or overflow. Unsigned fields reject a negative sign, including `-0`; signed fields accept `-0` as integer zero. No intermediate binary64 conversion occurs. Receivers using IEEE binary64 JSON numbers (such as JavaScript's default parser) cannot necessarily represent values above 2^53−1 exactly; use a documented decimal-string representation when those receivers need exact identity. Integer optional/frozen composition follows the local value rules below. The f32 JSON representation follows its separate finite binary32 rounding rules; callable, worker, native-ABI and schema reflection boundaries remain unchanged.


### Compose fixed-width local optional and frozen values

Use `T?` for an optional field with three distinct states (missing, null and present), and `T[]` for an immutable packed value array. The seven fixed-width integers and f32 now participate in these existing local value types. The existing nominal-record and nested-array rules apply. `present<T>(value)`, `missing<T>()`, `null_field<T>()` and `field_value<T>(field)` retain the ordinary state and checked-result behavior. A frozen array uses `freeze<T>(vector)`, `count_of<T>(array)`, `item_at<T>(array,index)` and `append_all<T>(destination,array)`; later mutations of the source vector do not change the frozen value, and indexed reads retain checked bounds.

```portal
record Sample { sequence:u64; readings:u16[]; quality:u8?; }
fn decode(text:str)->result<Sample> {
    arena { return json_decode<Sample>(text); }
}
fn main()->i64 {
    let r:Sample=value(decode(read_file(arg(1))));
    if has_value<u8>(r.quality) {
        print(u8_text(value(field_value<u8>(r.quality))));
    }
    print(value(json_encode<Sample>(r)));
    return 0;
}
```

Missing fields stay omitted, null stays null and present integer values are validated exactly. Native frozen values are owned Portal data, not a wire image or raw foreign buffer. f32 optional/frozen values work in local code and finite binary32 JSON schemas. Width-containing callable, named-worker and shared-context payloads, native C wrapper signatures and width-bearing record-vector results containing optional or frozen-array wrapper members remain outside this extension.


### Checked plain record batches

Return `result<vec<Record>>` from an ordinary local helper when a decoder or importer produces a batch of nominal plain-data records. Ordinary, typed and graph-v1 compilation accept records with scalar, enum, immutable string and recursively plain record members, including all native fixed-width integers and f32. For example:

    record Sample{port:u16;reading:f32;}
    fn decode(data:str)->result<vec<Sample>>{
        arena {
            let samples:vec<Sample>=vec_new<Sample>();
            if len(data)%6!=0{return err<vec<Sample>>("truncated");}
            var i:i64=0;
            while i<len(data){
                push(samples,Sample(try_u16(read_u16_le(data,i)?)?,read_f32_le(data,i+2)?));
                i=i+6;
            }
            return ok<vec<Sample>>(samples);
        }
    }

The caller checks the result, then uses the mutable vector's usual operations. Returning a vector already owned by an ancestor preserves identity. Returning across a closing arena copies its live entries and nested immutable string storage into the destination region, including reusable vector storage when present. Failure returns an owned error, not a partially successful batch. No new native foreign, worker or callable signature is granted for width-bearing records. Native resource vectors and width-bearing record results with optional/frozen wrapper fields remain unsupported here; existing typed legacy record behavior and scalar vector return paths stay unchanged.

Direct nominal payload enum values use the same owning map operations and signed key ordering. See [keyed outcomes](PAYLOAD-ENUMS.md#keyed-outcomes). A record containing an outcome is not a supported map value, and outcome accumulation is not added.
