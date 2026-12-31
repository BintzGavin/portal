# Local compiler startup

The default installation uses Python source. The managed installer can create a local CPython image with --precompile during install or upgrade. Keep that executable cache inside the matching SDK slot. Recreate the image on the target host and keep the exact source digest. Source mode is the fallback for incompatible image profiles. Do not edit a live installation.

## Graph project commands

On the supported single-threaded Linux launcher, use `portal check`, `portal effects`, `portal test`, `portal build` and `portal run` directly in a graph-v1 project. The launcher loads the graph frontend once per command. Each root in a multi-root command still gets a separate compiler process in manifest order. Checks still invoke native syntax checking. A run starts the executable separately and sends incremental build statistics to stderr. The ordinary edition and explicit --callables retain their own parsers.

Use `portal fast` for the optional [build choices](BUILD.md) or [a session](TEST-SESSION.md) to retain state across commands. A one-shot command keeps no new cache. Use [retained tests](KEEP.md) when you need a last passing executable. A successful ordinary build or run does not certify passing tests.

Switch to the previous 1.19 kit for the previous dispatch implementation. Stop existing sessions before switching.
