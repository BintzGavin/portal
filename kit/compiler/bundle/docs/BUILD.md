# Build choices for trusted local projects

Use the [meter project](PORTAL-GETTING-STARTED.md) after pinning rules. From its directory run `portal build` for a full build, or `portal build --incremental` for per-module objects under .portal/graph-incremental. Both normally write .portal/bin/meter. A failed command can leave a previous executable in place.

Full builds are the baseline. Use [cross-process receipt reuse](CACHED-BUILD.md) for repeated unchanged trusted graph-v1 builds, or the resident session for lower latency. Try incremental builds for repeated edits. An unsupported incremental configuration should be rebuilt in full. Optional --compact and --static-pie require separate host tooling and deployment review. This source variant makes no additional qualification claims for these options.

[Preview an edit](WORKFLOWS.md), [retain an executable only after tests](KEEP.md), [diagnose a project](PROJECT-CHECK.md), [run repeated full builds](FULL-SESSION.md) or [run a retained test session](TEST-SESSION.md). The CLI examples assume the selected installation's bin directory is on PATH.
