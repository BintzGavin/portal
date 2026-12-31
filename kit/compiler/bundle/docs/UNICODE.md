# Unicode 15.1 for native Portal

These two optional, offline packages operate on existing byte strings. Install either or both from this SDK in a project directory.

    portal add-stdlib unicode@15.1.0
    portal add-stdlib graphemes@15.1.0
    portal api --stdlib unicode
    portal api --stdlib graphemes

Use explicit aliases. This example should print Straße followed by a newline.

    use "pkg:unicode" as u;
    use "pkg:graphemes" as g;
    fn main()->i64{
     let a:result<str>=u::key("Straße");
     let b:result<str>=u::key("STRASSE");
     if !is_ok(a)||!is_ok(b){return 1;}
     if eq(value(a),value(b)){
      let p:result<str>=g::prefix("Straße🚋",6);
      if !is_ok(p){return 2;}
      print(value(p));print("\n");
     }
     return 0;
    }

## Choose the intended comparison

* nfc, nfd, nfkc and nfkd take one str and return result<str>. NFC composes canonically equivalent sequences where possible. NFKC and NFKD also discard some distinctions such as circled digits. Preserve original user input when that matters.
* fold implements full default case folding (C and F mappings). key implements canonical caseless matching per Unicode definition D145 by applying NFD, full default case folding and NFD again. Compare returned bytes with eq. Keep the version alongside persisted keys. Migration to another version may require rebuilding indices.
* Strings can contain NUL. Malformed UTF-8 returns a typed error. No replacement, truncation or implicit normalization occurs. Existing str equality, byte indexing, lengths and slices remain byte-based.
* count(s) returns result<i64> for the number of extended grapheme clusters. prefix(s,limit) returns result<str> containing at most limit complete clusters, as a slice of the original. It checks the whole input even at zero. Negative limits are errors.
* next_boundary(s,offset) returns result<i64> for the end byte offset of the first cluster of the suffix. Begin at zero and pass each returned position into the next call. Stop at len(s), where another call yields len(s). Negative, past-end or continuation-byte starts fail. This operation validates only the cluster and necessary lookahead. A scalar-aligned offset chosen inside a cluster restarts context there. Use valid_utf8 first when validating a complete untrusted input.

These are default Unicode algorithms. There is no language-specific tailoring, terminal cell width, word breaking, collation or confusable detection. Cluster count alone cannot predict visual width. In particular, key is unsuitable as a stand-alone identity or authorization check.

## Memory and builds

Ordinary, typed callable and graph-v1 programs use the same native implementation. Mappings, composition exclusions and properties are generated from the fixed UCD. Data is read-only and used by named parallel workers. The normalizer orders combining marks stably, switching from bounded insertion to counting sort for long runs. Scalar scratch arrays are released inside each transform. The result is allocated in the current arena. Use an iteration arena for repeated transformations in long-lived loops. Apply appropriate input limits before processing large untrusted buffers. Allocation exhaustion and capacity overflow follow the existing runtime panic policy.

Unicode transformation code and tables are emitted only on demand. A graph build places the implementation in its entry translation unit. An imported package can include code for its other operations even when only one is called. No ICU installation, locale setup or runtime data file is needed. This pilot was tested on x86-64 GNU/Linux only. There is no new platform qualification.

The public interface consists of the package functions. Identifiers beginning with the generated prefix remain unavailable for declarations. Internal calls carry an explicit Unicode revision. Restore the prior source and lockfile alongside an older SDK when rolling back projects using this feature.

## Data and reproduction

The generated tables are modified derivatives of Unicode 15.1.0 data, © 2023 Unicode, Inc. Keep lib/ucd/UNICODE-LICENSE.txt with distributed copies or accompanying documentation. The six source hashes in lib/ucd/sources.sha256 were verified against Debian unicode-data 15.1.0-1. Regenerating all six tables produced identical bytes. See [the provenance record](UNICODE-PROVENANCE.json). The Debian copyright file in lib/ucd/copyright is preserved verbatim. It cites older 10.0.0 and Emoji 6.0 paths. Those dates identify historical packaging text. The 1991–2026 notice in UNICODE-LICENSE.txt is a separate Unicode License V3 text. Neither notice establishes the data version. Owner review of the applicable notices is pending. Generated C embeds the Unicode license. To reproduce, run the following in a separate output directory with the exact UCD files identified by lib/ucd/sources.sha256.

    python3 lib/ucd/generate.py /path/to/ucd /tmp/generated pages

References are [Unicode 15.1](https://www.unicode.org/versions/Unicode15.1.0/), [normalization UAX #15](https://www.unicode.org/reports/tr15/tr15-54.html), [extended grapheme clusters UAX #29](https://www.unicode.org/reports/tr29/tr29-43.html) and [case folding data](https://www.unicode.org/Public/15.1.0/ucd/CaseFolding.txt).
