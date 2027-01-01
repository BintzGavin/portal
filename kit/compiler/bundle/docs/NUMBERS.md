# Fixed-scale text and checked formatting

    let cents:result<i64>=parse_fixed("-12.345",2);
    let text:str=value(fixed_text(value(cents),2));
    print(format("item {:04} | {}\n",7,text));

This prints `item 0007 | -12.35`. Production callers should check is_ok, match the result or propagate it with ? before extracting values.

* parse_fixed(text, places) returns result<i64>. It parses a signed decimal into scaled integer units with one rounding step. The input has an optional ASCII plus or minus sign, one or more digits and an optional dot followed by at least one digit. Leading zeros are accepted. No exponent, whitespace, separator or locale conversion. Extra digits round to nearest, ties away from zero. All bytes must belong to the grammar. Negative zero becomes zero. Scales 0 through 18 are supported. A malformed value, invalid scale or a rounded result outside signed i64 returns an error.
* fixed_text(units, places) returns result<str> with the same scale range and exactly that many fractional digits. Zero places omits the dot. No floating-point conversion is involved. Units are ordinary signed integers. Callers track scale and currency and choose a rounding policy appropriate to their domain.
* round(f64) returns a signed integer nearest to the represented binary64 value. Ties go away from zero. A result outside i64 traps. Use try_round(f64) for result<i64> instead. Parsing and multiplying a binary float can change a decimal tie. For example 0.5005 times 1000 rounds to 500 in binary64 here. parse_fixed("0.5005",3) produces 501.
* format requires a literal template. Use {} for str, i64, bool or f64 with its existing f64_text behavior. Use {:02} and similar for sign-aware i64 zero padding to a minimum width of 1 through 1024. Double braces produce literal braces. Up to 64 fields. Invalid templates, field counts and types are compile errors. Values are evaluated once in source order. String bytes, including embedded NUL, pass through unchanged. The result uses ordinary immutable region storage. Use a short arena in streaming loops.

Available in the ordinary, typed and graph-v1 compilers. Local declarations retain their names. No new worker permissions, automatic locale handling, printf directives, decimal arithmetic type or dynamic template interpreter. Compiler changes leave existing resource and incremental restrictions in place. Use a full build for stdin streams.

## Bitwise integer operators

Use `&` (AND), `|` (OR), `^` (XOR), and unary `~` (NOT) on signed 64-bit integer bit patterns. All operands and results are `i64`. There is no implicit conversion from bool or f64. Operations evaluate operands left to right, once.

`a << n` shifts the 64-bit pattern left, discards bits beyond bit 63, and fills the low bits with zero. It intentionally wraps the bit pattern; ordinary arithmetic remains checked. `a >> n` is arithmetic right shift, copying the sign bit. Both shift counts must be between 0 and 63 inclusive; invalid counts trap instead of masking or invoking undefined native behavior. For example, `1 << 63` is the minimum signed integer, and `-1 >> 63` is -1.

Binding, strongest first: unary operators; multiplication/division/modulo; addition/subtraction; shifts; AND; XOR; OR; ordered comparisons; equality; logical AND; logical OR. Binary operators at the same level associate left to right. Unlike C, `flags & mask != 0` means `(flags & mask) != 0`. Shift characters must be adjacent. Nested type arguments such as `result<vec<i64>>` still work.

    let mask:i64=(1 << 4) | (1 << 7);
    let active:bool=mask & (1 << 7) != 0;

These operations are available in ordinary, graph-v1 and typed compilation. Native lowering has explicit signed-pattern conversion and unsigned shifts rather than relying on implementation-defined signed C behavior. The repository's independent CRC32 example and native oracle tests cover binary file processing, signed extremes, precedence, short circuiting and invalid shift counts.

## Integer literals

Integer literals are signed i64 values with decimal, hexadecimal (`0x`), binary (`0b`) or octal (`0o`) spelling. Radix prefixes also accept uppercase letters. Single underscores may separate two valid radix digits, such as `0xFF_FF`, `0b1100_0010`, `0o755` or `1_000_000`. They cannot lead, trail or repeat. Numeric separators are not supported in floating-point literals.

All integer spelling forms share the same signed range; `0x7FFF_FFFF_FFFF_FFFF` is the largest i64 value, and `-0x8000_0000_0000_0000` is the smallest. A positive literal larger than that maximum is a compile error, not a reinterpretation of an unsigned bit pattern. For an all-ones bit pattern, use `~0`. No radix form changes the behavior of checked arithmetic.

The compiler normalizes integer tokens to their mathematical value before native lowering. The [PNG header example](https://github.com/BintzGavin/portal/tree/main/examples/png-header) uses hex constants and masks to inspect binary format headers and validate the IHDR checksum.


## Recoverable signed integer arithmetic

Ordinary signed `i64` arithmetic traps on overflow or invalid division. For an input-dependent calculation that should return an error instead, use `try_i64_add(a,b)`, `try_i64_sub(a,b)`, `try_i64_mul(a,b)`, `try_i64_div(a,b)`, `try_i64_mod(a,b)` or `try_i64_neg(a)`. Each returns `result<i64>`; arguments are signed integers and evaluated once in source order.

    fn line_total(quantity:i64, unit_price:i64)->result<i64> {
        return try_i64_mul(quantity,unit_price);
    }

Addition, subtraction, multiplication and negation reject any mathematical result outside the signed range. Division truncates toward zero; the remainder follows the numerator's sign. Both reject a zero divisor and the minimum integer divided by -1, matching the existing trapping operators. Error text is `i64 overflow`, `i64 division by zero` or `i64 modulo by zero`. Use `is_ok`, result matching, or propagation rather than extracting a failed result. No heap allocation or floating-point conversion is needed by these primitives.

Available in ordinary, graph-v1 and typed compilation. This does not replace trapping operators or introduce wrapping arithmetic.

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
