# Native file inspection through local child processes

Run a trusted system checksum tool once per input file and print its normal output in input order. Filenames are passed literally after `--` with no shell. This is an ordinary native application using the same reusable child supervisor as external build or analysis tools. It is not a new SHA-256 algorithm and does not read file bytes inside either language. Use a trusted `/usr/bin/sha256sum` on Linux, stable regular files with ordinary UTF-8 names and a local filesystem. The tool, not Portal, determines symlink and filename-escaping behavior.

```sh
portal compiler build main.portal --opt O2 -o /tmp/manifest-checksums
/tmp/manifest-checksums /path/to/one /path/to/two
```

The program stops with a nonzero exit if any child fails, times out or exceeds the capture limit. Output from already completed files is retained. This is a serial workflow; Blood also has a separate parallel batch API, and neither comparison claims parallel-process superiority. Both implementations use the same external program, 5-second per-child deadline, bounded output and explicit minimal environment. The comparison uses small outputs well inside their respective capture bounds.

For identical runtime and toolchain inputs, use independently installed Blood 0.0.28 and Clang 19.1.7, and the current and original Portal source kits:

```sh
python3 -B compare.py /path/to/rc14/portal /path/to/current/portal /path/to/blood /path/to/clang
```

The harness generates file fixtures and independent Python SHA-256 answers before either build. It checks normal input order, failure before and after prior successful output, missing input and directory rejection. It measures three fresh and repeated builds, complete stripped native sizes and seven interleaved native invocations per input size. The native runtime includes startup, capture, output and all checksum child invocations. Cache state is warm at the filesystem level; fresh Blood builds use new local databases but the compiler may retain shared caches.

## Observed on January 1, 2027 UTC

The supervisor previously used a 20 ms poll after a child's streams closed, even if the process exited almost immediately. RC15 uses direct-child pidfd readiness in that interval, with a bounded waitpid backoff when obtaining a descriptor fails. It does not change who reaps children or how output and deadlines are handled. A preliminary three-way [architecture experiment](architecture-experiment.json) with GCC 14.2 compared RC14, backoff-only and pidfd with backoff. At 150 files the median was 3,427 / 909 / 537 ms respectively, with identical output. An independent native reviewer also measured 65 ms closed-stream child computations at 81–84 ms before and 66–69 ms after, with no descriptor growth; real file descriptor exhaustion still passed with fallback.

The [final installed RC15 comparison](results.json) used Clang 19.1.7 O2 and official Blood 0.0.28. The same 180-file cohort and exact Python oracle produced:

| Files | Portal RC14 | Portal RC15 | Blood 0.0.28 |
| ---: | ---: | ---: | ---: |
| 8 | 198.21 ms | 55.73 ms | 44.57 ms |
| 64 | 1,521.44 ms | 316.31 ms | 352.78 ms |
| 180 | 4,123.12 ms | 752.51 ms | 702.05 ms |

At 180 files, this is about 5.5× faster than prior Portal. Blood remains faster for two of the three sampled sizes. The [initial prototype comparison](prototype-comparison.json) had RC15's process strategy slightly faster than Blood at all three sizes; timing varies materially in shared environments, so do not infer a universal runtime win. The current source and installed package checks preserve the exact result, timeout and refusal behavior.

| Measure | Portal RC14 | Portal RC15 | Blood 0.0.28 |
| --- | ---: | ---: | ---: |
| Complete stripped bytes | 18,904 | 18,912 | 376,800 |
| Fresh build median | 504 ms | 494 ms | 3,461 ms |
| Direct repeated build median | 481 ms | 637 ms | 7.81 ms |

All three binaries dynamically require libc only (the external checksum utility is a separate application dependency). Build and repeated-build numbers describe each tool's actual direct invocation and caching behavior, not identical cache modes. No broad language superiority follows.
