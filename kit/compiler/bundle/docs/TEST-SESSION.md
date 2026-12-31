# Retain passing builds in a session

Only use this opt-in mode with trusted graph-v1 code on a single-writer local GNU/Linux workspace. It runs native code with your privileges. Ordinary build sessions still do not run tests.

After pinning rules in the walkthrough, enter the work directory containing meter. Put the chosen bin directory on PATH.

    portal build-session --workspace "$PWD" --graph-incremental --keep-build
    {"id":1,"project":"meter","cases":"cases.json"}
    {"id":2,"project":"meter","cases":"cases.json"}
    {"quit":true}

Send one JSON line and wait for its reply before editing. Every request needs a project-relative cases file using the regular [case workflow](KEEP.md). Use --graph-full instead of --graph-incremental for streaming or O1. The SDK must be outside the workspace. This mode excludes prepared or raw native bindings, shared object stores, events and preview. For native receipts use the one-shot test command. All compiler, SDK, external fixture and system inputs must remain stable. Restart after changing installed tools or SDK.

The forked project command stages and runs each declared test and all entry cases, including after a cache hit. Only a complete pass with unchanged checked inputs replaces .portal/bin/NAME. Verify status ok and retained.sha256. retained.roots counts compiled or recovered executables and retained.reused counts those served from memory. An error can leave a prior successful executable. Its presence does not show the requested revision passed.

The bounded per-session cache keys executables by absolute source, profile and entire project source inventory. Driver and dependency checks use the corresponding graph backend. Changes to cases alone do not require recompilation. A cache miss always falls back to the selected compiler. Use --revalidate to force the driver and linker for every root. Incremental object files can still be reused. Full and incremental sessions can differ in diagnostics, binary bytes and edit latency. Start with full for one small file and try incremental for repeated edits to one module.

Use trusted stable files with no symlinks. Tests can have side effects. As with one-shot retention, this mode does not lock arbitrary inputs, provide isolation or protect against concurrent edits, transient changes followed by restoration, output interruption or power loss. Stop the session and use the previous kit for rollback.

## Stage test roots together

When an edit affects several test executables, try the following on a trusted multi-core Linux workstation. Use the same requests as above.

    portal build-session --workspace "$PWD" --graph-full --keep-build --test-history --roots 3

The optional --roots setting stages all roots before the first test. Choose 1 to 4 workers. They compile missing roots in isolated processes. Within this preparation stage, byte-identical native dependency receipts share one validation. Each entry still needs an exact source match and its own executable digest to reuse code. The coordinator checks inputs again, verifies each staged executable, then runs tests and cases in manifest order. No test result is cached. The old output remains in place on failure.

Use --test-history to recover prior successful revisions and isolate edits to a subset of imports. Without it the entire project source inventory must match for executable reuse. The memory and entry limits constrain the resident cache. Parallel compilers need additional working memory and temporary space. A single changed root, small project or busy machine may be faster without staging. Omit --roots for ordinary serial compile-and-test order, including on 1.20. You can also use --roots with --graph-incremental. Choose either --roots for parallel roots with one object compiler each, or --jobs to compile several modules inside one root. Equal object keys take a request-local file lock before compilation. This does not support simultaneous writers or external cache users.

Keep sources, SDK, compiler, headers and test inputs stable for the entire request. Tests must not generate build inputs for later roots. Only use local trusted tools, one writer and programs you trust to run. There is no filesystem isolation or guarantee against concurrent edits. Restart the session after toolchain changes.
