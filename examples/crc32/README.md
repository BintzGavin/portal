# CRC-32/ISO-HDLC

A complete file checksum program using the native signed i64 bitwise operators and bounded chunk reads. It uses the reflected polynomial 0xEDB88320, and the standard initial and final masks. This checksum detects common accidental data corruption; it is not a cryptographic hash.

From the repository root:

```sh
kit/compiler/bundle/bin/portal compiler build examples/crc32/main.portal -o /tmp/portal-crc32
printf 123456789 > /tmp/crc-input
/tmp/portal-crc32 /tmp/crc-input
# 3421780262
python3 -B qa/bitwise-native.py
```

The test compares independently to Python's zlib on ten actual files per compiler route, including arbitrary binary bytes and inputs crossing 64 KiB chunk boundaries.

## Equivalent Blood 0.0.28 application

The original implementations in this directory both stream a stable regular file in bounded 64 KiB chunks and apply the same eight-round bitwise CRC algorithm per byte. They use their respective standard file APIs, reject missing/nonregular inputs and symlinks, and print the unsigned CRC as decimal. I/O-error exit-code details differ; the comparison requires nonzero failure status, not the same diagnostic text. No zlib call, table lookup or special checksum primitive is used by either candidate. The independent Python oracle uses zlib.

Run with already installed Portal, official Blood 0.0.28 and compatible Clang 19.1.7. Use the ordinary toolchain environment required by your Blood/Clang installation:

```sh
python3 -B examples/crc32/compare.py /absolute/path/to/portal /absolute/path/to/blood /absolute/path/to/clang
```

Both candidates passed 12 positive and five negative independent fixtures, then 20 process-inclusive timed executions per candidate. The final timings are three alternating builds with fresh local Blood DBs, their direct repeat, and five alternating native runs per file size. Both stripped programs link only libc. The separate GNU graph/native-cache comparison verifies the actual output on each hit but is not directly comparable to a Clang build invocation.

| Measure | Portal RC10 | Blood 0.0.28 |
| --- | ---: | ---: |
| Stripped native executable | 14,608 B | 125,824 B |
| Fresh local build, median | 437 ms | 1,260 ms |
| Direct unchanged build, median | 389 ms | 7.58 ms |
| 64 KiB runtime, median | 1.58 ms | 1.79 ms |
| 1 MiB runtime, median | 10.81 ms | 11.02 ms |
| 8 MiB runtime, median | 120.71 ms | 87.53 ms |
| 32 MiB runtime, median | 283.15 ms | 282.55 ms |

In another complete run, fresh builds were 420 vs 1,105 ms, direct repeats 388 vs 4.81 ms, and 8 MiB / 32 MiB native file runs 75.35 vs 70.88 ms and 321.40 vs 296.76 ms. On the final run the optional Portal GNU graph native helper reached 8.30 ms median unchanged-build hits. The native RSS wrapper observed the same coarse 640 KiB peak on both; this is not strong evidence of memory equivalence. Timing variation is significant on this host. Portal has a reproducible code-size and fresh-build advantage on this task; Blood's direct warm-build advantage and some larger checksum runtime wins remain. This is one additional ordinary application proof, not a claim of language-wide superiority.
