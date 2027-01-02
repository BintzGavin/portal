# Hexadecimal decoding qualification

The two application fixtures execute as normal native Portal programs.
Compare exact RC94 and RC95 source or installed SDKs:

    python3 -B native-workloads.py --stock OLD/bin/portal --portal NEW/bin/portal --cc gcc --out results.json

The application runner freezes independent binary artifact and
line-record byte oracles, checks emitted native output in ordinary, typed
and graph-v1 modes, then times ordinary whole-process execution in seven
shuffled alternating samples. It does not compute performance from an
instrumented trace. Run in a quiet local environment.

The memory-only comparator does a complete memchr scan followed by
the same fresh-region allocation, full-input vector load and half-output
store as the decoder. It intentionally omits nibble validation/packing.
It requires AVX2 hardware and is a measured comparator, not a theoretical
memory bandwidth guarantee:

    python3 -B run-floor.py NEW/bin/portal --cc gcc --out floor-results.json

For actual managed profile selection, use the released source kits and
installed C drivers:

    python3 -B lifecycle.py --prior-kit OLD_KIT --kit NEW_KIT --gcc gcc --clang clang --out checked

The managed runner combines exact output and generated-C comparison,
native guard-page checks, prior width-worker controls, and actual
verified upgrade, rollback and reselection for source and precompiled
frontend profiles. All recorded hashes are byte digests; they are not
signatures. Earlier variant experiments are recorded separately from the
retained implementation.
