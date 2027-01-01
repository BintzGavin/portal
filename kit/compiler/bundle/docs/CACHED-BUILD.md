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
