# Checking several roots in one project

In a trusted graph-v1 project on single-threaded Linux, run one of these commands.

    portal check --diagnostics grouped
    portal fast check --diagnostics json

Both explicitly use the isolated worker path. The regular check command still prints separate diagnostics for each root. All modes check the entry and each manifest test independently, in order. Each compiler invocation still stops at its first failure. Run check again after repairing it. These reports never edit sources or suppress checks. Use test for a release decision.

Grouped output keeps one OK or FAIL status per root on stdout and prints each source cause once on stderr with the affected roots. JSON writes one object to stdout containing ok, roots and diagnostics. Each root has file and ok. Failed roots also have cause, a zero-based index into diagnostics. Successful roots with compiler output include output. Exit zero means all passed. Invalid CLI, project, manifest or driver setup can fail before a report, so handle a nonzero exit without JSON too.

Each source diagnostic has code, project-relative file, message, one-based line and Unicode character column, and span. The two numbers in span bound a half-open UTF-8 byte range in the original file, including any CRLF bytes. At EOF both offsets are equal. Only use offsets on the exact checked revision. The span locates the offending token, which may follow an omitted delimiter. For suggested edits run Assist on an affected root and verify the source digest.

The report groups compiler-identified syntax tokens, local use paths and qualified module lookup errors only when file, content digest, position, code, message and emitted diagnostic match. It preserves opaque errors separately even when their text matches. Missing manifest roots get source.root with a file and no synthetic span. Package validation, some parser paths, ordinary type errors and external driver failures may yield compiler with only a message. Non-UTF-8 driver bytes use replacement characters. Use the normal check command for original driver output.

Keep sources, configuration and tools stable during check. No cache or cross-run grouping is involved. The diagnostic reporter does not provide isolation from untrusted projects or concurrent edits.
