# Ordinary project compiler startup qualification

The ordinary standard Linux launcher removes redundant Python process starts. Check/test share loaded compiler implementation for one invocation, fork a fresh compiler process for each root, and preserve each native validation call. Build/run/effects take the direct workspace route without the fork. The classic launcher, native configuration and customized startup fallbacks remain available. No persistent cache, new OS support, or ABI change.

## Reconstructed and independently installed source

The sealed RC98 source was reproduced from the exact public RC97 kit and verified by source hash after a cloud snapshot rollback. Two deterministic source archives match. Actual managed source/GCC and image/Clang RC97→98→97→98 lifecycle completed. Held catalog, revision worker and independent modular warehouse outputs, prior vector semantics, negative isolated-root and invalid-build controls, custom Python startup, semantic edit/restore and binary hashes were verified. The actual warehouse check preserved nine target probes and nine syntax-only native driver calls in both versions. Three shuffled paired installed check trials per profile, same fixture:

| Profile | RC97 CPU median | RC98 CPU median | Speedup |
|---|---:|---:|---:|
| Source GCC | 2224.555 ms | 1004.923 ms | 2.21× |
| Image Clang | 2755.208 ms | 1437.458 ms | 1.92× |

See [fresh paired measurements](installed-check-pairs.json), [actual installed qualification](installed-qualification.json), [independent workload oracle](warehouse-oracle.json), and [reproducible lifecycle runner](qualify-installed.py). Process peak RSS is per process (not aggregate process-tree memory). PSS could not be measured. No universal speed claim.

## Historical exact candidate observations before snapshot rollback

These observed medians refer to the exact three recovered code blobs before version and provenance sealing, but the prior raw trial files were lost with the cloud snapshot. The fresh installed measurements above are independently retained. Historic 120 timed samples, three paired native trials per task/driver: catalog edit check GCC 403→269 ms, Clang 405→275; revision worker GCC709→566, Clang759→600; nine-root warehouse edit check GCC2310→846, Clang3028→1463; warehouse native tests GCC2842→1441, Clang3260→1931. Historical 186 native and 24 compatibility controls completed, exact binary hashes and native-driver calls matched. Prior stock and competing route/fork trials informed command-specific route choice; no workload-specific tuning. No fresh Blood or Rust benchmark was performed.
