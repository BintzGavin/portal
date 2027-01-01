# Reuse a verified full build across CLI invocations

Use this opt-in command on trusted single-writer graph-v1 Linux projects, without native binding configuration:

    portal cached-build --project /absolute/path/to/project

Run it again with the same SDK, project, compiler, optimization profile and environment. The first successful build uses the traced full-build backend and writes the normal executable in .portal/bin/NAME. The second prints `Reused .portal/bin/NAME` only if the exact receipt still matches. `--opt O2` is the default; `--cc gcc` selects the driver. Use ordinary `portal build` whenever you want a fresh compile regardless of the receipt. The new command runs no tests.

A per-project private .portal/cached-full.json receipt binds the output digest and permissions, current source and vendor inventory, installed SDK manifest and all SDK file/directory identities, tool and native dependency identities, resolved header bytes, interpreter, boot and a digest of the process environment. It stores no environment values or compiled payloads. A miss executes a genuine traced full build. It does not accept prepared native bindings. Compiler diagnostics prevent creation of a new reusable receipt. It uses the same ordinary output transaction as the graph full session; errors leave any earlier executable intact, but that does not mean the requested revision passed.

This is local build acceleration, not a security mechanism. Use only the supported local host, stable files and trusted ordinary toolchain. Do not share a cache with another user, concurrent writer, process with mutable external build inputs, or an untrusted workspace. The receipt is not signed; a same-user malicious process could change it. Data paths are not an OS sandbox. A cache cannot prove that native state or a concurrent writer did not change and restore an input between checks. Use fresh builds and actual native tests for release qualification.

## Measured local benefit

With RC7 on the observed Linux x86-64, GCC 14.2 and CPython 3.12.16 host, eight alternating pairs of ordinary graph builds and cross-process hits gave the following wall-time medians. The program's actual output was checked after every invocation.

| Application | Ordinary full build | Receipt hit |
| --- | ---: | ---: |
| Signed range scan | 377 ms | 105 ms |
| Native directory inventory | 390 ms | 102 ms |

This reduces repeated CLI work by roughly 72–74% for these apps without keeping a worker alive. It remains slower than the optional resident session and Blood's measured warm persistent cache; Python startup dominates a short hit. See [resident full builds](FULL-SESSION.md) if your editor can keep one session open. These are not broad performance or production claims.

## Optional native launcher

RC8 adds a locally compiled cache launcher that avoids starting Python on an exact hit. On the supported Linux GNU host, with GCC and the existing OpenSSL development headers/library installed, create a new executable outside the SDK and the project:

    portal native-cache --out /absolute/path/to/portal-cache
    /absolute/path/to/portal-cache /absolute/path/to/current/bin/portal /absolute/path/to/project
    /absolute/path/to/portal-cache /absolute/path/to/current/bin/portal /absolute/path/to/project

An initial miss executes the real cached-build command and writes its ordinary receipt plus a private native guard. A valid hit prints Reused with the native receipt qualifier. The optional fourth and fifth arguments select the compiler and optimization (for example, gcc O2); both default to gcc O2. Use stable absolute paths and environment. The native path is qualified for the modern portal.json graph layout.

The guard includes all checked source/header/output/receipt hashes and identities of traversed directories, SDK files, compiler and native dependencies. Directory additions/removals force conservative misses. The launcher checks the exact environment, boot, interpreter and compiler resolution, and its own source version. A truncated or altered guard fails its payload digest. This is accidental-change detection for trusted single-writer use, not authentication or a general security boundary. A miss always calls the regular Python SDK, which validates the current project and build. Recompile the optional helper when its source changes. OpenSSL is a host-provided dependency and is not bundled; neither is a precompiled helper.

Actual source tests checked separate-process native hits, same-size source edits with original mtime, newly introduced and removed files, profile and environment changes, corrupt or mode-changed output, damaged guards and receipts, failed source compile, symlinks and a modified SDK. The existing cached-build command remains available without the helper.

| Application | RC7 Python receipt hit | RC8 native receipt hit |
| --- | ---: | ---: |
| Signed range scan | 106.36 ms | 9.15 ms |
| Directory inventory | 114.77 ms | 9.79 ms |

Nine alternating exact-hit runs on Linux x86-64, GCC 14.2, CPython 3.12.16 and OpenSSL 3.5.10; actual executable output was verified each time. The helper is 22,360 bytes on this host and dynamically links libcrypto, which is separate from the generated application's own dependencies. The native path cuts receipt-check latency by about 91%; Blood's warm direct cache remains faster at about 5 ms in the earlier comparison.

## Fixed-width integer control

The current native-width candidate has a two-module graph-v1 full-build control that exercises these integer types and verifies their application output on first build, exact reuse, a source-edit miss and subsequent hit. Modifying the width runtime header without updating the installed SDK manifest is refused and leaves the last successful executable intact. Incremental partitions separately bind the staged width helper snapshot to every module object key and resident dependency fingerprint. This does not qualify the optional native launcher for new width configurations. Continue using a verified installed SDK rather than editing it in place.
