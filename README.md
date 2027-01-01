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

See the [developer guide](kit/compiler/bundle/docs/PORTAL-GETTING-STARTED.md) and [release operations](kit/RELEASE.md). [Janus](https://github.com/BintzGavin/janus), the application execution layer, is independent of Portal.
