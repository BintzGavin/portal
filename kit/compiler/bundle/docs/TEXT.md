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

Each operation uses time linear in input length and one output allocation for nonempty valid input. Decoders validate all input before allocating. Output is immutable and owned by the current region under the existing arena rules; return from an arena follows existing owned-return copying. Encoders trap on size overflow, and allocator exhaustion remains fatal as elsewhere. Bound untrusted input before use; no streaming or implicit whitespace normalization is provided. Local declarations retain precedence. The operations add no external effects; ordinary, typed and graph-v1 monolithic builds plus ordinary/graph incremental builds and local named-worker use are exercised on Linux GNU.
