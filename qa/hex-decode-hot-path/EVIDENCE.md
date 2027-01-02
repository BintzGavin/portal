# Native hexadecimal decode hot-path qualification

Baseline: Portal 1.22.0-rc.94 source bundle SHA-256 df26a7a2a172feb16546c023c160162197e9340468dbd09a3f51b0db71c5c991.

## Root cost and attempted alternatives

The existing implementation validated each ASCII character and repeated branch-heavy nibble classification when writing output. The candidate uses a scalar table for small input, tail and portable cases; baseline SSE2 on x86-64; and runtime-detected AVX2 and AVX-512F/BW paths. Complete validation still precedes allocation. No changes to input limits, error result, ownership or encoded bytes. The optimized runtime is emitted only when a resolved hex_decode intrinsic is present.

Competing table-only, SSE2, AVX2, AVX-512 and tiny scalar dispatch paths were evaluated. A further packed multiply-add pairing variant was rejected: it improved cache-resident synthetic inputs but regressed larger inputs. The retained code uses ordinary vector nibble-pair construction. ISA selection uses detected host support and general input-size crossovers, not application identity or fixture data.

## Native application evidence

Two independently generated unrelated native workloads used exactly the same inputs and output oracle in both builds (16 MiB binary artifact in ASCII hex; variable-length line-record stream). Timed whole process includes input/output, native runtime and allocation. Seven alternating samples; median elapsed time. Other frontend modes are functional, not timed.

| Compiler | App | RC94 median | Candidate median | Speedup |
|---|---|---:|---:|---:|
| GCC | archive | 335.53 ms | 68.88 ms | 4.87× |
| GCC | records | 77.04 ms | 10.38 ms | 7.42× |
| CLANG | archive | 254.32 ms | 63.88 ms | 3.98× |
| CLANG | records | 53.83 ms | 10.53 ms | 5.11× |

All twelve actual compiler-mode/application pairs match exact independent binary output. Nine non-hex-decode codec-only generated C controls match RC94 byte-for-byte.

## Measured memory floor

On one AMD EPYC 9V74 Linux GNU host, the comparator is deliberately simpler than decoding: full-input memchr, same region allocation of half input size, explicit full-input AVX2 loads and half-output stores. It touches the same logical 2.5 bytes per input byte (two reads plus half write), under the same first-touch allocation pattern. This is an empirical comparator, not an absolute theoretical hardware limit. Seven shuffled samples with warm-up; medians.

| Input | Candidate | Memory-only comparator | Candidate / floor |
|---:|---:|---:|---:|
| 4 KiB | 0.0002 ms | 0.0001 ms | 1.89× |
| 1024 KiB | 0.0635 ms | 0.0322 ms | 1.97× |
| 32768 KiB | 4.4739 ms | 3.9577 ms | 1.13× |
| 131072 KiB | 48.1184 ms | 44.5997 ms | 1.08× |

At 128 MiB input the candidate processes 6.49 GiB/s of logical memory traffic versus 7.01 GiB/s for the matched comparator. At large memory-resident inputs, measured candidate time approaches the same-allocation comparator. Cache-resident inputs retain more computational overhead; no claim that all sizes achieve the memory limit.

## Correctness

Five C guard-page cohorts passed 1,710,081 controls each: dispatched GCC and Clang, forced SSE2, forced AVX2 and portable scalar fallback. Validation covers all 256 byte values at vector lane and tail boundaries, output exactness and invalid-input no allocation/no partial output. Incremental ordinary and graph builds invalidate previous RC94 objects, produce exact bytes and reuse unchanged candidate objects. Existing native byte-codec regression passed 541 independent vectors/rejections in every ordinary, typed and graph-v1 mode for GCC and Clang (3,246 total), plus worker, shadowing, incremental, pure-effect, argument and API catalog checks.

No new hardware/host support, branch/coverage semantics, safety limit changes, or universal speed claim. Candidate is not a published release.

## Exact RC95 packaged and installed rerun

Actual managed RC94 to RC95 upgrade, rollback and reselection passed with separately verified source/GCC and precompiled frontend/Clang installations from the deterministic unsigned source archive. The same app inputs and oracle were rerun against the two installed versions:

| Installed profile | App | RC94 median | RC95 median | Speedup |
|---|---|---:|---:|---:|
| source | archive | 326.88 ms | 29.10 ms | 11.23× |
| source | records | 75.15 ms | 10.53 ms | 7.14× |
| image | archive | 207.05 ms | 31.80 ms | 6.51× |
| image | records | 72.46 ms | 8.83 ms | 8.20× |

Exact RC95 GCC source comparator rerun (separate seven-sample medians):

| Input | RC95 | Memory-only comparator | RC95 / floor |
|---:|---:|---:|---:|
| 4 KiB | 0.0002 ms | 0.0001 ms | 2.21× |
| 1024 KiB | 0.0473 ms | 0.0311 ms | 1.52× |
| 32768 KiB | 3.5145 ms | 3.3179 ms | 1.06× |
| 131072 KiB | 43.5186 ms | 38.4425 ms | 1.13× |

Both installed profiles passed another 1,710,081 guard-page controls each, prior native-width worker controls, worker-local hex codec and late invalid-input refusal. Legacy codec-only generated C and executable bytes remained identical; rollback and reselection rebuilt the exact corresponding prior/new executable. All inventory checks passed. These focused results do not replace the last full historical release matrix.
