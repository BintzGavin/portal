# Native fixed-width integer wire vectors

The checked read_vector<T>(data, offset, count, big_endian) returns a fresh typed vector and buffer_write_vector<T>(out, vector, big_endian) appends explicit wire byte order to a buffer, returning its checked byte count. The eight supported integer widths are i8/u8/i16/u16/i32/u32/i64/u64. Arbitrary byte alignment is supported. Bounds and representational allocation/capacity failure are checked before allocation or buffer mutation; prior argument effects are not undone. No record or float serialization. Existing scalar operations and worker/policy restrictions remain unchanged.

Two frozen applications process signed sample strips and full-range event IDs. Existing scalar implementations pre-size their vectors. Seven randomized paired complete native executable runs per driver/workload/size include input parsing and exact output. CPU time is child user+system; process peak RSS is not an entire process tree or PSS. Results are exact pre-version A source, not an extracted-kit timing claim.

| Driver | Workload | Size | Scalar CPU ms | Bulk CPU ms | Scalar/bulk |
|---|---|---|---:|---:|---:|
| gcc | samples | small | 0.964 | 0.675 | 1.43x |
| gcc | samples | large | 20.922 | 7.910 | 2.65x |
| gcc | ids | small | 0.619 | 0.888 | 0.70x |
| gcc | ids | large | 20.139 | 12.217 | 1.65x |
| clang-19 | samples | small | 0.805 | 0.769 | 1.05x |
| clang-19 | samples | large | 23.434 | 8.321 | 2.82x |
| clang-19 | ids | small | 0.737 | 0.854 | 0.86x |
| clang-19 | ids | large | 14.396 | 12.912 | 1.11x |

The large sample strips improve materially; small event-ID inputs are slower on both drivers. The separate 32 MiB same-endian u16 decode including fresh allocation is close to allocation-matched byte-copy reference: GCC 22.121 vs 22.688 ms, Clang 21.945 vs 21.599 ms. Some 2 MiB and swapped paths are farther from copy; allocator/page residency and timing variance limit hardware conclusions. The direct byte-copy reference is not an equivalent endian or typed-language implementation.

A competing block-local C11 restrict hint was tested on identical inputs and rejected, despite both variants passing correctness. Five randomized kernel invocation pairs (seven inner repeats at two sizes) and eleven paired complete app samples per driver/workload are retained. GCC 2 MiB native/swapped decode slowed 0.564 to 0.731 / 0.368 to 0.604 ms; Clang native improved 0.116 to 0.074 but swapped slowed 0.063 to 0.085 ms. Clang 32 MiB native and swapped slowed, GCC near tie, and complete apps were mixed. The copy-reference itself varied between runs. Selected A has no added restrict hint; B is not shipped.

Exact pre-version source passed 203 correctness, 112 complete executable timing and 172 native-kernel rows, including all widths and explicit endian, portable fallback, ownership and guard pages, representational refusal before mutation, argument order, generic modes/effects and incremental edit/restore. Final source archive produced twice, five files byte-identical and both verified. Actual extracted managed source/GCC and image/Clang installs passed all 96 held contract/mode combinations, six all-width mode controls, RC99 upgrade/rollback/reselection. No new OS, architecture, ABI or unconditional speed claim.

[Correctness](correctness.json), [paired whole apps](whole-app-pairs.json), [kernel comparator](native-kernel.json), [rejected competitor raw receipt](restrict-ab.json), [installed lifecycle](installed-lifecycle.json), [frozen manifest](frozen.json), [fixture generator](freeze.py), [native runner](qualify.py), [kernel harness](kernel.c), [competitor runner](restrict-ab.py), [installed lifecycle runner](installed-lifecycle.py).
