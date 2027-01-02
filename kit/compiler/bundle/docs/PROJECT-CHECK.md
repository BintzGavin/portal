# Checking several roots in one project

In a trusted graph-v1 project on single-threaded Linux, run one of these commands.

    portal check --diagnostics grouped
    portal fast check --diagnostics json

Both explicitly use the isolated worker path. The regular check command still prints separate diagnostics for each root. All modes check the entry and each manifest test independently, with results in manifest order. Each compiler invocation still stops at its first failure. Run check again after repairing it. These reports never edit sources or suppress checks. Use test for a release decision.

Grouped output keeps one OK or FAIL status per root on stdout and prints each source cause once on stderr with the affected roots. JSON writes one object to stdout containing ok, roots and diagnostics. Each root has file and ok. Failed roots also have cause, a zero-based index into diagnostics. Successful roots with compiler output include output. Exit zero means all passed. Invalid CLI, project, manifest or driver setup can fail before a report, so handle a nonzero exit without JSON too.

Each source diagnostic has code, project-relative file, message, one-based line and Unicode character column, and span. The two numbers in span bound a half-open UTF-8 byte range in the original file, including any CRLF bytes. At EOF both offsets are equal. Only use offsets on the exact checked revision. The span locates the offending token, which may follow an omitted delimiter. For suggested edits run Assist on an affected root and verify the source digest.

## Optional bounded parallel project check

For a trusted local graph-v1 project with several independent entry/test roots, opt in to fixed-size process waves:

    portal fast --roots 4 check
    portal fast --roots 2 --project /path/to/project check --diagnostics grouped
    portal fast --roots 4 check --diagnostics json

Width is 1–4 compiler children. Each root still runs the complete canonical frontend, package validation and actual native C syntax check in an isolated process; no successful or failed result is reused across roots or runs. Each wave stages logs privately and reports them in manifest order, preserving raw per-stream bytes in ordinary output and existing structured cause matching in grouped/JSON mode. All present roots are checked even if earlier roots fail; missing-root behavior is unchanged. Link profiles and prepared/native manifests are not supported by this opt-in check path. The default serial check and retained check session are unchanged.

The source tree and vendor inventory are snapshotted before reading the project manifest, checked before launch, and compared after every wave. A changed source tree invalidates the command, rather than publishing a mixed-revision green result. This guard requires a trusted stable regular project tree without symlink entries; it is not a filesystem snapshot or a concurrent-writer sandbox. Keep the compiler and environment stable. Parallel root processes may raise aggregate peak memory; use `--roots 1` or the default serial check on memory-constrained hosts. Temporary wave logs are removed when done; no executable is created or replaced by check.

In a local repeated fresh-process experiment with five, six, eight and twelve graph roots, width four reduced median check wall time by approximately 35 to 56 percent versus the serial check. Sampled summed process-tree peak RSS rose from about 50 to 52 MiB to 135 to 142 MiB; total CPU time remained roughly unchanged (within nine percent in this sample). The summed RSS can count shared pages more than once. These runs were not OS-cache-cold, and they do not establish a universal speedup. Start with two children when CPU or memory is limited and use the serial default when memory is constrained or the host is busy.

The report groups compiler-identified syntax tokens, local use paths and qualified module lookup errors only when file, content digest, position, code, message and emitted diagnostic match. It preserves opaque errors separately even when their text matches. Missing manifest roots get source.root with a file and no synthetic span. Package validation, some parser paths, ordinary type errors and external driver failures may yield compiler with only a message. Non-UTF-8 driver bytes use replacement characters. Use the normal check command for original driver output.

Keep sources, configuration and tools stable during check. No cache or cross-run grouping is involved. The diagnostic reporter does not provide isolation from untrusted projects or concurrent edits.

## Retained check session with native runtime headers

Agent editors that check arbitrary source edits repeatedly can keep a local check session alive:

    portal check-session --workspace "$PWD" --native-runtime-check

For each edit, send one JSON line with the source and source root:

    {"source":"/absolute/workspace/main.portal","root":"/absolute/workspace"}

Add `"edition":"graph-v1"` for that edition or `"callables":true` for typed callable mode; do not combine them. Send `{"quit":true}` to release the session.

The session privately prepares the two canonical native runtime headers once with a qualifying GCC on trusted Linux. It still runs the complete semantic frontend and actual native C syntax check on each changed request. A successful verified native-header request reports `native_runtime_header` as `runtime.h` or `runtime_base.h` and the generated source digest. If the compiler does not confirm the precompiled header, the header or dependency identity changes, flags are unsupported, or an ordinary native diagnostic is needed, it uses the existing canonical check. Successful ordinary fallback checks retain their familiar exact-hit receipt; a PCH success is not an exact-hit cache receipt. The default one-shot check and existing check-session mode are unchanged.

The private artifacts are session-scoped; no PCH binaries are shipped or shared. Use a trusted local compiler and source tree. This opt-in path focuses on changed-source feedback, not application execution performance.

## Explicit trusted C driver in a retained check session

Start portal check-session --workspace ROOT --cc DRIVER to keep the compiler implementation loaded while running a fresh native syntax check on each check request, using the selected driver. Requests may use ordinary mode, callables or graph-v1 edition; assist uses the same native driver and emit-c remains a source-only operation. The ready reply adds driver, target and check_policy: fresh-native. Check responses report cache: bypass; repeated source still invokes the actual driver. No GCC dependency receipt or precompiled native runtime header is claimed for explicit-driver sessions. Omit --cc to use the existing GCC default receipt and runtime-header options; combining those options with explicit --cc is refused.

The explicit driver is resolved at session startup. A changed loaded SDK implementation or directly selected executable requires restarting the session. Trusted wrapper behavior and transitive native dependencies remain the responsibility of the local toolchain owner. Stable trusted source inputs and the existing platform scope still apply.

For native runtime diagnosis, use portal diagnose --cc DRIVER SOURCE -- [args]. It builds the actual debug executable with the same explicit driver and resolves native stack locations with GNU addr2line. Portal assist --cc DRIVER already selects the native syntax driver. Omit --cc to retain default GCC. No new host or ABI is implied.

## Authored module call arity

When a shared ordinary function changes its parameter count, the direct compiler check or build reports the authored module alias or local function name at the actual callee token, with expected and actual argument counts. After the existing semantic checker refuses that first direct call, it may list up to 32 further distinct authored direct calls to already resolved, checked ordinary signatures whose argument counts also disagree. It does not attempt type recovery or report all semantic errors. Resolve failed declarations and other compiler errors normally, then check again. Successful generated C and native behavior are unchanged; failed builds do not replace the previous executable. Structured Assist retains its primary diagnostic metadata.
