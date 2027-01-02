# Native JSON scanner hot-path qualification

Baseline: Portal 1.22.0-rc.95 source bundle 7572b8db8a47da69ba8ff82d2124ed646e4ddb632b1c8fe2069d98e7b9020173.

## Root cost and alternatives

The actual RC95 shared DOM/typed scanner examined each byte of ordinary JSON strings, and copied ordinary bytes individually after the first escape. The selected implementation uses a bounded portable word/SSE2/CPU-detected AVX2 scanner and copies ordinary escaped-string runs in bulk. Whole-document UTF-8 validation, exact parser offsets and error text, Unicode surrogate handling, ownership, decoder limits, and duplicate-key checks are unchanged.

Five independent alternatives were examined in alternating trials: scalar bulk copying, portable word scan, baseline SSE2, AVX2, and AVX-512. The AVX2 choice materially improved both ordinary long spans and escape processing. The AVX-512 variant regressed long plain-string parsing in the measured host; specialized short-copy endpoint writes regressed serializer cohorts, and two-/four-vector unroll variants regressed sparse-escape parsing at larger input sizes. These alternatives were rejected rather than retained behind workload-specific heuristics.

## Independent native whole-application results

The diagnostic-report DOM workload and variable-length multilingual typed catalog are independently generated application fixtures. A third dense short-field control checks for regression. Native whole-process medians include input and output, document/record ownership, validation, and serialization, not just the kernel. Nine shuffled alternating runs; other frontend modes tested exact output but not timed.

| Compiler | Workload | RC95 median | Candidate median | Speedup |
|---|---|---:|---:|---:|
| GCC | reports | 26.23 ms | 11.91 ms | 2.20× |
| GCC | catalog | 14.79 ms | 10.83 ms | 1.37× |
| GCC | dense-short | 11.06 ms | 11.30 ms | 0.98× |
| CLANG | reports | 31.07 ms | 12.79 ms | 2.43× |
| CLANG | catalog | 40.62 ms | 21.43 ms | 1.90× |
| CLANG | dense-short | 21.27 ms | 14.47 ms | 1.47× |

All eighteen paired native application/mode/compiler outputs matched exact independent canonical bytes. The GCC dense-short control was near parity (2.1% slower on its median), so there is no claim that all JSON shapes improve.

## Kernel and memory comparison

Actual linked RC95/selected C runtime comparison on the measured AMD EPYC 9V74 Linux GNU host, 8 MiB decoded span, five shuffled medians:

| Escape spacing | Operation | RC95 | Candidate | Speedup |
|---:|---|---:|---:|---:|
| none | parse | 8.390 ms | 0.342 ms | 24.51× |
| none | quote | 11.319 ms | 1.130 ms | 10.02× |
| 256 bytes | parse | 51.002 ms | 0.944 ms | 54.01× |
| 256 bytes | quote | 9.700 ms | 0.848 ms | 11.44× |
| 16 bytes | parse | 38.934 ms | 7.273 ms | 5.35× |
| 16 bytes | quote | 14.866 ms | 6.083 ms | 2.44× |

An independent comparison cohort used native libc quote search for plain parsing, and scan followed by fresh-region bulk copy for escaped parsing/quoting. This omits required syntax and escape conversion and may use different buffers/cache locality. It is an empirical comparator, not a strict lower bound. At 8 MiB plain parse, selected AVX2 took 0.181 ms versus 0.100 ms for single-condition libc quote search; escaped parse at 256-byte spacing took 0.529 ms versus 0.905 ms for the separate-buffer scan-plus-copy comparator. At 16-byte spacing, measured parse 4.661 ms versus 0.925 ms comparator, quote 4.733 ms versus 1.050 ms. Dense escape event handling remains farther from memory-only behavior, and results must not be extrapolated to arbitrary escape patterns.

## Native correctness

Guard-page differential runs checked 1,771,896 string parse/quote cases per cohort using stock and candidate, including exact parser byte offset, borrow vs scratch output, valid/malformed escapes, arbitrary bytes and existing serialization cap behavior. Rolling differential digest b658a6799dd75903 was identical. Candidate scanner independently passed 1,971,969 all-byte and lane/tail checks per dispatched GCC and Clang, forced SSE2 and portable word fallback cohort. Tracked candidate run: zero live blocks/readers.

Existing frozen width and binary32 JSON fixtures plus new native malformed string, offset, duplicate-key and prior cap controls passed 2,520 exact native RC95/candidate pairs across GCC/Clang and all three modes; independent frozen expected values checked. Ordinary/graph prior object invalidation and unchanged candidate reuse passed, as did three exact non-JSON emitted-C controls.

No new host, dependency, limit, cache, timeout, worker/FFI, or general performance claim.

## Exact RC96 installed results and dense-control investigation

Both managed source/GCC and precompiled frontend/Clang installations rebuilt from the deterministic unsigned source release archive. Exact old/new DOM output and typed error text/offset, prior hex-only C and executable parity, all three native modes, and installed tracked guards passed. Upgrade, rollback and reselection each rebuilt the exact corresponding executable and verified inventories.

Installed whole process wall medians (nine paired trials):

| Installed profile | App | RC95 | RC96 | Speedup |
|---|---|---:|---:|---:|
| source | reports | 58.21 ms | 21.14 ms | 2.75× |
| source | catalog | 38.82 ms | 24.31 ms | 1.60× |
| source | dense-short | 30.47 ms | 42.03 ms | 0.73× |
| image | reports | 32.22 ms | 14.82 ms | 2.17× |
| image | catalog | 23.58 ms | 13.83 ms | 1.70× |
| image | dense-short | 21.01 ms | 15.05 ms | 1.40× |

The installed source dense-short wall cohort was slower and unusually variable on the shared host (old 16–102 ms, candidate 17–146 ms). This finding is retained, not hidden as an outlier. To investigate a genuine processing regression, the exact RC96 kit and RC95 baseline were rerun with both native processes pinned to logical CPU 8, warmed, and measured as 25 shuffled paired child CPU-time trials (user plus system). This controls off-core waiting; it does not remove all hardware contention.

| Compiler | App | RC95 median CPU | RC96 median CPU | Median speedup | Candidate faster pairs |
|---|---|---:|---:|---:|---:|
| GCC | reports | 28.228 ms | 12.763 ms | 2.21× | 25/25 |
| GCC | catalog | 20.514 ms | 11.260 ms | 1.82× | 25/25 |
| GCC | dense-short | 12.669 ms | 11.640 ms | 1.09× | 20/25 |
| CLANG | reports | 32.297 ms | 12.880 ms | 2.51× | 25/25 |
| CLANG | catalog | 21.123 ms | 12.955 ms | 1.63× | 23/25 |
| CLANG | dense-short | 13.126 ms | 13.069 ms | 1.00× | 15/25 |

The CPU-time dense-short control was near parity or modestly faster (GCC 1.088×, Clang 1.004×). This resolves evidence of a large deterministic scanner regression in this control, not a guarantee about every small JSON document or hardware/load pattern. No extra code path or workload-specific tuning was introduced in response to the wall-time outlier.
