# Checked mutable vector append qualification

The two ordinary applications aggregate actual native raster run-length
strips and typed catalog batches. Normal baseline source uses a
length snapshot and a get/push loop; candidate source uses the new
checked primitive. A separately built reserve-plus-per-element prototype
isolates the effect of contiguous copying. Both application inputs and
held inputs use independent exact output oracles.

Replay the native application comparison with exact SDKs:

    python3 -B native-apps.py --stock OLD/bin/portal --candidate NEW/bin/portal --cc gcc --out apps.json

The optional reserve-loop SDK is a development comparison, not a
production option. Application measurements record per-child user and
system CPU time, wall time and observed process peak RSS in 15 shuffled
trials. Use an available logical CPU with --pin-cpu if desired.

The isolated generated-C kernel measures actual emitted Portal code,
fresh and preallocated destination storage, malloc/realloc calls inside the
append operation and a matched preallocated memmove comparator:

    python3 -B run-kernel.py --stock OLD/bin/portal --candidate NEW/bin/portal --cc gcc --out kernel.json

The kernel is separate from whole-application timing. It does not claim
that all vector elements or whole applications benefit equally.

Native semantic qualification checks aliasing, argument order, nested
ownership, legacy/typed types, direct payload enums, shadowing, effect
boundaries, representational overflow before mutation, generated-C
parity for existing array/vector APIs and ordinary/graph incremental reuse:

    python3 -B qualification.py --stock OLD/bin/portal --portal NEW/bin/portal --cc gcc --out qualification.json

Replay managed source/image qualification using two complete exact kits:

    python3 -B lifecycle.py --prior-kit OLD_KIT --kit NEW_KIT --gcc gcc --clang clang --out checked

The additional generated-C managed-overflow guard checks reference-bearing
cell-vector refusal before any destination allocation or modification.
No fault injection or crash-recovery guarantee is claimed; allocator
exhaustion remains fatal as for ordinary vector insertion.
