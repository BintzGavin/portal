# Native directory inventory

A complete read-only command-line utility: from a canonical, stable local directory, count regular files, descendant directories, other entries (including symlinks), and logical file bytes, without reading file payloads or following symlink entries. It rejects a non-directory input, a directory deeper than 16 below its root, or more than 4,096 entries in one directory. Use trusted, well-formed UTF-8 names and no concurrent changes. It is not a filesystem sandbox; the Portal host API additionally rejects symlink path components and parent traversal. The Blood comparison does not claim those additional protections.

Two independent, original source implementations use their respective native filesystem APIs. Both perform actual metadata reads. The fixture oracle uses Python os.walk and lstat, not either implementation's output.

## Reproduce

Install the current Portal RC6 from source and use an independently installed official Blood 0.0.28 with compatible Clang. The Blood source workspace has no outside package dependencies. The test harness builds disposable sparse fixtures, including dangling symlinks, with generated data. It requires no network.

```sh
portal compiler build main.portal --opt O2 -o /tmp/inventory-portal
(cd blood && blood build --offline --release --opt 2 -o /tmp/inventory-blood)
strip -o /tmp/inventory-portal-stripped /tmp/inventory-portal
strip -o /tmp/inventory-blood-stripped /tmp/inventory-blood
python3 verify.py /tmp/inventory-portal-stripped /tmp/inventory-blood-stripped
python3 build-compare.py "$(command -v portal)" "$(command -v blood)" "$(command -v clang)"
```

The comparison uses one source file per implementation. The build script separately measures O2 direct builds against a fresh local Blood DB (shared object caches may persist), unchanged repeated builds, and the opt-in resident Portal GNU graph session. These are not identical caching modes.

## Observed result, January 1, 2027 UTC

Linux x86-64; Portal 1.22.0-rc.6; Blood 0.0.28 official release; GCC 14.2 and Clang 19.1.7. Seven independent file-tree oracle fixtures and five negative controls passed for all three tested binaries (21 positive and 15 negative executions). Fixtures range from zero regular files to 4,650 files, with sparse sizes far beyond 32-bit totals. Both programs use libc only as their dynamic dependency.

| Build | Stripped bytes | Fresh direct build median | Unchanged direct repeat median |
|---|---:|---:|---:|
| Portal O2 / Clang | 18,744 | 365.71 ms | 377.65 ms |
| Blood O2 / Clang | 149,192 | 1,045.96 ms | 4.88 ms |

A second complete build-script run reproduced the tradeoff (fresh 370.94 vs 1,122.87 ms, direct unchanged 355.89 vs 4.64 ms, resident Portal median 9.46 ms). The Portal executable is roughly one-eighth the size of Blood's on this workload. Blood's direct warm cache is much faster. Portal's separate resident GCC graph full-build session reused every one of six unchanged requests (7.16–10.52 ms each, median 8.22 ms; initial build 709.33 ms including startup). Clang emitted two generated-C parentheses warnings in the Portal direct build; successful diagnostic-bearing builds are not retained by the resident full session.

| Regular files | Portal GCC O2 ms | Portal Clang O2 ms | Blood Clang O2 ms |
|---:|---:|---:|---:|
| 260 | 1.528 | 1.632 | 1.430 |
| 555 | 1.575 | 1.420 | 1.590 |
| 4,000 | 4.425 | 4.937 | 4.630 |
| 4,650 | 5.994 | 5.865 | 7.455 |

Process-inclusive medians of eight alternating-order runs, using the same stable fixture. Timing is noisy at these short durations; do not generalize these small runtime differences. Fresh direct build medians use three alternating pairs and a new local DB per Blood run; no claim of a globally cold object cache. Source lengths were 988 and 1,137 bytes (Portal and Blood, excluding descriptors). These results establish that both languages implement the same useful file-system task and expose a size/build/cache tradeoff. They do not establish overall language superiority or production readiness.
