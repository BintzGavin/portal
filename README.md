# Portal

A general-purpose native systems language designed for agent-driven development.

Portal explores what a compiler can do when the primary author is an agent: help the developer locate affected code, make precise edits, validate the outcome and produce efficient native programs.

Install from the [canonical Portal source repository](https://github.com/BintzGavin/portal). The [PyPI package `portal`](https://pypi.org/project/portal/) is a separate Python project.

## Build from source

This checkout contains the complete source developer kit under [`kit/`](kit/). The current source candidate compiles on a Linux x86-64 GNU environment using Python and GCC. The kit has an offline installer and versioned local package catalog. Start in the repository root:

```sh
cd kit
SDK=$(mktemp -d)/portal-sdk
python3 -B install.py "$SDK" --doctor
python3 -B install.py "$SDK" --verify
P="$SDK/current/bin/portal"
"$P" --version
```

Use a dedicated persistent directory if you want to retain this installation. The [support matrix](kit/compiler/bundle/docs/SUPPORT.md) records the qualified host versions. Doctor exercises actual native programs on the installed toolchain; it does not turn additional hosts into qualified platforms.

Create a minimal graph project and run its native tests:

```sh
"$P" --edition graph-v1 new hello
cd hello
"$P" test
"$P" build
.portal/bin/hello
```

Portal provides reusable packages, pinned dependencies, direct caller discovery, precise diagnostics, and reviewable [selective native test and revision-bound entry-case fixtures](kit/compiler/bundle/docs/IMPACT.md). Optional [cross-process cached builds](kit/compiler/bundle/docs/CACHED-BUILD.md) reuse a verified unchanged graph executable without a resident worker. The same guide describes the optional locally compiled native cache launcher. Serial compilation is the default; optional retained sessions can parallelize several affected entry and test roots when CPU and memory permit.

For a native application beyond the starter, see the [weighted route planner](examples/routing), with a reproducible independent correctness oracle and scale checks. The [PCM WAV metadata inspector](examples/wavinfo) demonstrates checked binary parsing and sparse large-file I/O without loading the payload. The [measurement sorter](examples/readings) demonstrates finite binary64 sorting and checked input processing. The [signed-reading ledger](examples/ledger) demonstrates structured branches and loop control. The [native range scan](examples/range-scan) uses a counted half-open range and file-backed fixtures. The [directory-inventory comparison](examples/tree-inventory) shows a real filesystem utility in both Portal and Blood, with an independent oracle and measured size/build/runtime tradeoffs.

The [reachability example](examples/reachability) uses the pinned generic [FIFO package](kit/compiler/bundle/docs/FIFO.md) for a real breadth-first traversal.

The [time-window example](examples/time-window) uses the pinned generic [sorted collection search](kit/compiler/bundle/docs/SEARCH.md) for projected-key binary bounds on sensor records.

The [native file inspection example](examples/manifest-checksums) runs a trusted external checksum tool on each input using the lower-latency child supervisor. The [process I/O guide](kit/compiler/bundle/docs/COMMUNICATE.md) explains fallback behavior.

The [read-only inventory report](examples/inventory-report) queries an existing SQLite database with bound parameters. Explicit [SQLite access modes](kit/compiler/bundle/docs/SQLITE.md) distinguish read-only, read-write-existing and create, without changing the legacy open behavior. Read-only governs the main database, not permissions to write other files (for example, trusted SQL can issue VACUUM INTO).

The four native [binary byte codecs](kit/compiler/bundle/docs/TEXT.md#binary-byte-encodings) in the next candidate provide checked canonical Base64 and hexadecimal conversion for arbitrary bytes, including binary JSON payloads and trace identifiers.

## Optional prepared shared libraries (Linux x86-64 GNU)

By default, `portal native prepare` pins and stages local static archives as
before. A trusted project can set top-level `"linkage": "shared"` in its
existing format-1 preparation spec to use installed pkg-config libraries
instead. Shared preparation requires one or more version-pinned pkg-config
packages per binding, no explicit static libraries, canonical host shared
objects and an unambiguous, complete ELF SONAME/NEEDED closure. Only
restricted installed include/link flags are accepted. Preparation and
verification inspect bytes and metadata; they do not execute library code
or fetch dependencies.

```sh
"$P" native prepare --project "$PWD" --spec native-spec.json --out prepared
"$P" native verify --project "$PWD" --receipt prepared/receipt.json
"$P" compiler --edition graph-v1 build main.portal --source-root "$PWD" \
  --native-receipt prepared/receipt.json -o app
```

The opt-in route supports monolithic graph check/build with installed GNU
GCC. It stages pinned direct libraries in pkg-config link order. GNU as-needed
may omit unused libraries; every actual DT_NEEDED entry must remain within
the verified closure. Compiler-selected SQLite, math, zlib and dynamic-loader
runtime dependencies (and implicit libc) are independently snapshotted and
closure-verified at build time; explicit libraries are staged by exact
SONAME rather than unpinned search flags. Output ELF metadata and observed
dependencies are rechecked before publication. It does not
support incremental, retained/test-keep, distribution or policy builds.
No runtime isolation or runtime integrity guarantee: the executable uses
the normal system dynamic loader and installed libraries. Use only trusted
local native code and installed dependencies. No compiler ABI enlargement
or new package installation is implied. The native QA demonstrates actual
installed libcurl version and exact unchanged static zlib artifacts.

## Release qualification

<!-- BEGIN CURRENT RELEASE PROOF -->
**Current recorded release: 1.22.0-rc.34.** [Install qualification](qa/release-qualification-rc34.json) passed 12 native application/control groups across 4 combinations of CPython 3.12.16, CLANG 19.1.7, GCC 14.2.0, and source/locally precompiled frontends on Linux x86-64 (glibc). Every recorded support probe and post-use inventory check passed. Source bundle manifest SHA-256: `b1fdeed5d2ab0ea7329f60f894d828b6e23d25a803b724c4fde34162ee0030d7`. This is recorded local evidence, not a general production or additional-platform guarantee.
<!-- END CURRENT RELEASE PROOF -->

RC34 is a focused optional SHA-256 source qualification. The last full 296-group integrated matrix is [RC33](qa/release-qualification-rc33.json). RC34 adds no new full matrix or platform/registry guarantee.

After recording the current release matrix, refresh this proof with `python3 -B qa/readme-proof.py` and verify it with `python3 -B qa/readme-proof.py --check` before assembling the public source release. Historical results below remain unchanged.

The [release test matrix](qa/release-qualification.py) installs both source and locally precompiled frontends into temporary directories, tests the actual resulting executables with each supplied C driver, and verifies the installed inventory again. Run with installed toolchains, for example:

```sh
python3 -B qa/release-qualification.py \
  --python /usr/bin/python3.13 --cc /usr/bin/gcc \
  --out /tmp/portal-qualification.json
```

Add repeatable `--python` and `--cc` flags for an available toolchain. The installer doctor and revision-bound entry fixture suite use the default GCC; application tests and the explicit doctor use each selected driver.

[Recorded RC16 results](qa/release-qualification-rc16.json) cover 136 groups across eight supported source/precompiled frontend and toolchain configurations on Linux x86-64 GNU. The new matrix includes an actual read-only SQLite inventory query using the available host SQLite 3.46.1 runtime. [SQLite mode tests](qa/sqlite-open-mode-results.json) cover 120 independent native ledger query results plus explicit access, prepared write refusal, legacy fallback and unchanged database file controls across both C drivers and all three compiler modes. Managed RC15→16 install, upgrade, rollback and reselection passed. Source bundle SHA-256: `38db6f9177762dc22d65d326a2150950c0e6e20de0653e5e72dd8a18f56c872f`.

[Recorded RC15 results](qa/release-qualification-rc15.json) cover 128 check groups across the same eight toolchain and frontend combinations. **All eight** now pass the published local support probe, including CPython 3.12.16; no new OS or architecture is claimed. The native process supervisor also passed [424 outcome controls and four 128 KiB binary echo checks](qa/process-supervision-results.json) across GCC and Clang, with both pidfd readiness and the forced fallback path. The fallback covers system calls that return an error; sandbox policies that terminate the process are outside this support scope. The installed source kit upgraded from RC14, passed its native application, rolled back and reselected RC15. Verified bundle SHA-256: `c5596098b6163dd4074374c75572a6b06fd27396586139150a68b4accacce604`.

[Recorded RC14 results](qa/release-qualification-rc14.json) cover all eight combinations of CPython 3.13.5 and 3.12.16, GCC 14.2.0 and Clang 19.1.7, and source and locally precompiled frontends. All 120 application/control groups passed on Linux x86-64 GNU (15 per cohort), now including locked FIFO reachability and projected search over real sensor queries. The four 3.13.5 combinations passed the recorded support probe; 3.12.16 remains outside that published matrix. Exact bundle manifest SHA-256: `998d26e65882ef626b0ef7d4e1e2be1ba3750e733101b2de0ab90960017c546a`. No new platform support is claimed.

[Recorded RC12 results](qa/release-qualification-results.json) cover eight combinations of CPython 3.13.5 and 3.12.16, GCC 14.2.0 and Clang 19.1.7, and source and precompiled frontends. All 104 check groups passed on one Linux x86-64 GNU host. Four combinations on 3.13.5 also passed the existing support probe; 3.12.16 remains outside the recorded support matrix despite passing these local application checks. Tests cover packages, Unicode, routing, binary file parsing, sorted data, checked arithmetic, native integer maps, CRC, durable FIFO and revision-bound entry cases. These results do not establish other operating systems, architectures, optional native libraries or a general production guarantee.

See the [developer guide](kit/compiler/bundle/docs/PORTAL-GETTING-STARTED.md) and [release operations](kit/RELEASE.md). [Janus](https://github.com/BintzGavin/janus), the application execution layer, is independent of Portal.
