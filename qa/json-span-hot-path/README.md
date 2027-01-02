# Native JSON span hot path

The prior RC95 JSON parser and serializer scan each ordinary byte; after
an initial escape the parser appends every ordinary byte individually.
The selected implementation keeps full-document UTF-8 validation and the
existing parser grammar, uses exact bounded span classification, and copies
ordinary decoded runs in bulk. It uses portable word/scalar scanning,
baseline SSE2 on x86-64, and detects AVX2 at runtime. It does not change
the JSON byte/node/depth limits, failure result, schema, or ownership.

Replay the paired whole-program oracles against two SDKs:

    python3 -B native-workloads.py --stock OLD/bin/portal --portal NEW/bin/portal --cc gcc --out results.json

This builds normal native applications in the three frontend modes,
checks deterministic independent exact byte outputs, and measures ordinary
whole-process wall time in nine shuffled alternating runs. It includes
a dense short-field control rather than assuming uniform gains.

Replay the string-kernel profile and memory-only comparators:

    python3 -B run-profile.py --stock OLD/bin/portal --portal NEW/bin/portal --cc gcc --out profile.json

The single quote search and scan-plus-copy comparators omit required
syntax classification/conversion. They have different data locality and
are not strict physical lower bounds; they provide useful context for
where the implementation remains CPU- or memory-limited.

Replay native typed/DOM malformed inputs and previous independent
fixed-width/binary32 JSON fixtures from this repository:

    python3 -B native-errors.py --stock OLD/bin/portal --portal NEW/bin/portal --prior-qa .. --cc gcc --out errors.json

Replay installed source/image lifecycle with two complete source kits:

    python3 -B lifecycle.py --prior-kit OLD_KIT --kit NEW_KIT --gcc gcc --clang clang --out checked

The lifecycle verifies prior and new native executable reconstruction,
exact error output, prior unrelated hex optimizer parity, tracked native
guard-page checks and actual managed upgrade, rollback, and reselection.
The raw variant comparisons are separate from the retained implementation;
none changes the public JSON format or its existing limits.

For noisy shared hosts, separately measure paired native child CPU time
(user + system) with a chosen available logical CPU and warmed executables:

    python3 -B paired-cpu.py --stock OLD/bin/portal --portal NEW/bin/portal --cc gcc --pin-cpu CPU --out cpu-results.json

The runner records 25 shuffled paired CPU and wall measurements for each
ordinary native application and retains every sample. CPU time excludes
off-core waiting; it does not eliminate cache or hardware contention.
