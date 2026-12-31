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
