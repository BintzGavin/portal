# Checked mutable vector append qualification

Baseline: Portal 1.22.0-rc.96 at exact public commit 154112bc89aa6318b8baf7f528ccbb5c65bf7e70.

## Capability and ownership

Applications no longer need a hand-written get/push loop or a separately frozen array to append another mutable vector. The checked try_extend intrinsic returns the appended count; both arguments are evaluated exactly once, in source order, before either length is captured. An empty source succeeds with zero. Self append duplicates the original prefix exactly once. Same vector type required; legacy and typed vectors remain distinct. Plain values, immutable text/nested records, unit enums and direct payload enums are supported. Reusable text cells and active payloads retain existing owning insertion behavior. No new wrapper/FFI/worker/sharing capability is introduced.

The implementation checks the existing signed length and representational allocation range before any destination modification, computes capacity once and uses contiguous native memmove for reference-free values. Text and payload elements use existing owning insertion after reserve. The allocator exhaustion/per-value failure policy remains fatal, exactly like existing vector insertion. This is not transaction rollback of argument side effects.

## Whole native applications

Independent generated RLE raster strips (4,602,361 native u16 samples) and nested-text typed catalog batches (6,752 records) aggregate child-owned vectors. Exact held raw bytes and summary/serialized catalog oracles are compared. Baseline source uses an ordinary length-snapshot get/push loop; reserve-loop experiment uses one reserve but per-element push; retained bulk path uses the generic append contract. Fifteen shuffled trials pinned on one logical CPU; child CPU time includes the complete native executable, not isolated kernel timing.

| Compiler/profile | Workload | Ordinary baseline CPU | Retained append CPU | Speedup |
|---|---|---:|---:|---:|
| GCC source | raster | 17.762 ms | 14.276 ms | 1.24× |
| GCC source | catalog | 3.824 ms | 3.993 ms | 0.96× |
| Clang source | raster | 20.080 ms | 13.621 ms | 1.47× |
| Clang source | catalog | 4.905 ms | 4.786 ms | 1.02× |
| GCC installed source | raster | 17.652 ms | 13.122 ms | 1.35× |
| GCC installed source | catalog | 3.742 ms | 3.631 ms | 1.03× |
| Clang installed image | raster | 16.822 ms | 11.744 ms | 1.43× |
| Clang installed image | catalog | 5.030 ms | 5.023 ms | 1.00× |

The nested-text catalog is near parity (GCC direct cohort 4.2% slower) because existing text ownership work remains; no bulk-copy claim is made for references. Observed process peak RSS did not materially distinguish the two application builds. The capability eliminates boilerplate and repeated checks without changing ownership.

## Isolated native copying and measured comparator

Actual emitted ordinary C linked against the native region allocator. Competing ordinary get/push, checked one-reserve/per-element and retained one-reserve/memmove paths were measured with identical input/output. Linker wrappers count malloc/realloc calls only inside append. A preallocated direct memmove comparator provides a useful measured reference for contiguous copying, not an absolute hardware bound. Seven alternating trials, pinned core, same source and destination byte counts.

| Compiler | Input | Baseline loop | Reserve loop | Bulk append | Direct memmove comparator |
|---|---|---:|---:|---:|---:|
| GCC | 2 MiB preallocated | 1.4807 ms | 1.1749 ms | 0.0525 ms | 0.0523 ms |
| GCC | 32 MiB preallocated | 23.1828 ms | 17.8734 ms | 4.2537 ms | 3.4161 ms |
| CLANG | 2 MiB preallocated | 1.1126 ms | 0.7455 ms | 0.0540 ms | 0.0565 ms |
| CLANG | 32 MiB preallocated | 16.5933 ms | 11.8546 ms | 3.2356 ms | 3.4770 ms |

Fresh append of 1,048,576 u16 values required one malloc and 16 reallocs in the ordinary loop, versus one malloc and zero reallocs in checked bulk append. GCC measured 1.4925 → 0.0526 ms in this kernel; Clang 1.1872 → 0.0760 ms. Fresh 32 MiB allocations remain more expensive than preallocated copying. These are emitted-kernel results, not whole-application, text-vector or allocation-memory guarantees.

## Native guardrails and source package

Ordinary, typed and graph-v1 GCC/Clang exact held outputs, generic inference, both aliasing argument evaluations, self append, child-arena text, mixed reusable and ordinary vectors, retired cells and old observers, nested records, direct active payload enums and imported/local name shadowing passed. Six compile-negative cases per mode check arity, nonvector arguments, mismatched widths, legacy/typed mix, unsupported wrapper records and forbidden worker effect. Exact preexisting legacy vector edits, reusable-cell operations, frozen append_all and payload-vector generated C stayed byte-identical (12 controls per driver). Effect classification, native generated-C POD and managed overflow refusal before mutation, scratch growth, tracked zero live blocks/readers and incremental ordinary/graph compile/reuse passed.

Managed source/GCC and locally precompiled frontend/Clang RC96→97→96→97 installations from the exact unpacked unsigned source archive ran the applications, repeated semantic qualification, preserved prior JSON-only C and executable parity, refused the new intrinsic on rollback without replacing the existing candidate executable, and reconstructed exact new output after reselection. All inventory checks passed. No publication or additional whole-matrix, host, FFI, concurrency or registry claim.
