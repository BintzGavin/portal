# Text 0.1.0

In a project, run portal add-stdlib text@0.1.0 --alias text and import the pinned source package.

    use "pkg:text" as t;
    fn main()->i64{
     let parts:t::Parts=value(t::split_once(" A =b=c","="));
     print(t::lower_ascii(t::trim_ascii(parts.before)));
     print(t::percent_encode(parts.after));return 0;
    }

The code prints ab%3Dc. split_once returns result<Parts> with before and after fields. Use is_ok or propagate failure if uncertain. Missing and empty separators yield distinct errors. Short delimiters are preferred since candidate prefix matches can cost the full delimiter length. For repeated splitting use the linear matcher described in FIELDS.md. trim_ascii trims the ASCII whitespace bytes documented there. lower_ascii changes A through Z only. percent_encode escapes all bytes other than RFC 3986 unreserved ones as uppercase percent triplets, including slash and space. Pass a single component, not a complete URL.

basename(path) returns the bytes after the last slash. stem(path) removes a final extension after the leading dots of the basename. Both accept arbitrary byte strings without looking at the filesystem. Use a short lexical arena per item when processing streams. All functions are Portal source, with no new compiler behavior required for the package.

## Binary byte encodings

Four native builtins convert arbitrary bytes (including NUL and malformed UTF-8) without a locale or external library:

| Function | Result | Contract |
| --- | --- | --- |
| `base64_encode(data:str)` | `str` | RFC 4648 standard alphabet with `+` and `/`, required `=` padding where needed. |
| `base64_decode(text:str)` | `result<str>` | Standard alphabet only; reject missing/excess padding, internal padding, nonzero pad bits, whitespace and URL-safe symbols. Empty input succeeds. |
| `hex_encode(data:str)` | `str` | Two lowercase hexadecimal digits per byte. |
| `hex_decode(text:str)` | `result<str>` | Both letter cases accepted; even length required; reject whitespace, prefixes and all non-hex bytes. Empty input succeeds. |

    fn unpack(path:str)->result<str>{
        let encoded:str=try_read_file(path)?;
        return base64_decode(encoded);
    }

This reads a Base64-only file, not a MIME or PEM wrapper. Use a JSON field for encoded binary data, or hexadecimal for text trace identifiers. These are byte encodings, not encryption or hashing. Decoder errors are `invalid base64` and `invalid hex`; no partial decoded value is returned.

On the qualified Linux x86-64 GNU target, hex decoding uses vectorized ASCII validation and conversion with SSE2, optional AVX2 and optional AVX-512BW selected only when supported by the current CPU/OS, and scalar lookup for tiny inputs, tails and the portable fallback. Complete validation still precedes allocation. Other codec-only programs keep their original generated C. This is a native implementation optimization, not a changed byte or error contract or a general performance guarantee.

Each operation uses time linear in input length and one output allocation for nonempty valid input. Decoders validate all input before allocating. Output is immutable and owned by the current region under the existing arena rules; return from an arena follows existing owned-return copying. Encoders trap on size overflow, and allocator exhaustion remains fatal as elsewhere. Bound untrusted input before use; no streaming or implicit whitespace normalization is provided. Local declarations retain precedence. The operations add no external effects; ordinary, typed and graph-v1 monolithic builds plus ordinary/graph incremental builds and local named-worker use are exercised on Linux GNU.

## Bounded byte patterns

Pin the optional source package with
`portal add-stdlib patterns@0.1.0 --alias pat`. It supplies a small,
explicit matcher for filtering already obtained names, labels or other
arbitrary byte strings. For example:

    use "pkg:pat" as pat;
    fn main()->i64{
      let selected:result<bool>=pat::matches("reports/*.csv","reports/jan.csv");
      if !is_ok(selected){return 2;}
      if value(selected){print("selected\n");}
      return 0;
    }

The pattern matches the **entire input**. `*` matches zero or more bytes,
`?` matches exactly one byte, and a backslash quotes only star, question mark
or backslash. Every other byte is literal; empty matches only empty, and
consecutive stars have the same meaning as one. Matching is case-sensitive
and ignores locale. Slash, leading dot, newline, NUL and non-UTF-8 bytes are
ordinary bytes; a question mark can match a byte within a UTF-8 character.
There is no character-class or regular-expression syntax. Portal source
string escaping is separate (e.g. `"\\?"` in source denotes one literal
question mark pattern).

`validate(pattern:str)->result<bool>` returns true on a valid pattern or
an error. `matches(pattern:str,data:str)->result<bool>` validates first,
then returns true or false, or one of these domain errors:
`pattern limit` (more than 256 pattern bytes), `pattern escape` (dangling
backslash or quoting any other byte), or `pattern input limit` (more than
4096 input bytes). These limits include escaped bytes, not Unicode characters.
No partial match or implicit truncation is returned.

The source matcher uses constant auxiliary state and no recursive
backtracking or per-match collection. It retries the suffix after the
latest star, with worst-case O(pattern bytes × input bytes) work, bounded
by the limits above. It is not a claim of linear-time matching for every
input. It neither enumerates nor accesses the filesystem, interprets
shell expressions, nor performs path containment or authorization. Apply
it only to explicit values obtained under the application's own policy.
The package introduces no compiler or runtime ABI change.
