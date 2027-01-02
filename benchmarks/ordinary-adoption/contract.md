# Held-out ordinary application contracts (frozen before implementation)

## Catalog diff CLI
Run with DIRECTORY OLD_LEAF NEW_LEAF. Each UTF-8 TSV file contains zero or more
records, exactly key TAB label TAB integer-cents, LF separated, optional final LF.
A key is 1–64 ASCII letters, digits, dot, underscore, hyphen. Label is 1–80
UTF-8 bytes, no tab/newline/CR. Cents is 1–10 ASCII decimal digits in 0..1000000000.
Leading zeroes are accepted. Duplicate keys, malformed rows, invalid UTF-8,
wrong types/counts or out-of-range numbers reject the entire run with exit 2
and no output. Missing/unreadable file or input above 4 MiB returns exit 3 and
no output. Paths are trusted stable local files; no filesystem sandbox claim.

For the union of keys, output only additions, removals and changed label/cents,
ordered by ASCII key, each as:
key TAB added|removed|changed TAB old_label TAB old_cents TAB new_label TAB new_cents LF.
Missing sides are two empty fields. Finish with
summary TAB added_count TAB removed_count TAB changed_count TAB unchanged_count LF.
Cents render in base ten without leading zeroes. Exact output bytes required.
Exit 0 on success, exit 1 for wrong invocation.

## Revisioned JSON-lines worker
One process reads stdin, emits exactly one JSON response line per input line
(with LF), flushed promptly while the producer remains connected; no greeting.
A final nonempty unterminated frame is processed. Empty input yields no output.
Frame bound 1024 bytes including LF. Oversized frames are drained as one
response with status too_large, revision 0, value empty. Subsequent lines remain
usable. JSON must be UTF-8; each request must contain exactly the unique fields
op:string, key:string, rev:int64 (nonnegative, no boolean), value:string.
Unknown/duplicate/missing fields, malformed JSON, nonfinite or wrong types,
invalid command, key outside ASCII [A-Za-z0-9_.-]{1,32}, value above 256 UTF-8
bytes or unpaired surrogate return invalid, revision 0, empty value.

Responses contain exactly status:string, revision:int64, value:string;
compare decoded object values (JSON whitespace/escape spelling not observable).
GET requires op=get, rev=0, value=""; returns ok/current revision/value for live
key, missing/current revision/empty for absent or deleted key (never seen=0).
PUT requires expected rev equal current revision, otherwise stale/current
revision/empty; success stores value (including empty), increments revision,
returns ok/new revision/value. DELETE requires value="", checks expected
revision, returns stale on mismatch; missing/current revision/empty if already
absent, otherwise deletes logically, increments revision, returns ok/new
revision/empty. Tombstones retain revision to prevent stale writes after
delete/recreate. Invalid requests never change state. No external service,
authentication, persistence or concurrency required for this local trusted
subprocess protocol. Exit 0 at clean EOF; errors of the transport itself may
exit nonzero.

Measure clean direct native build, source size, whole application runtime,
binary size and child RSS. For worker verify actual live response before
closing stdin in addition to bulk transcript. Each language uses stock
documented APIs, no compiler changes. Separate genuine inability/limitations
from performance. Rust unavailable in current environment; no install.
