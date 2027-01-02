# Finite floating wire vectors

The existing checked read_vector<T> and buffer_write_vector<T> forms now accept f32 and f64. The selected implementation A validates all exponent bits and complete byte/representational bounds before allocating a read result or reserving a write buffer; no partial vector or output occurs on a nonfinite value. Native and portable read paths preserve finite IEEE bit patterns, including signed zeros, subnormals, and both finite maxima. Explicit endian, arbitrary input alignment, existing arena ownership and worker/policy restrictions remain. There is no record-memory encoding, new host or foreign ABI change.

## Public reproducible correctness

The [fixture generator](freeze.py) creates original synthetic bit fixtures; the [frozen manifest](frozen.json) records independent expected bytes and case metadata. No measured geospatial data is distributed here. Run the [native control runner](native-controls.py) on the extracted SDK with GCC and Clang; run the [managed install lifecycle](installed-lifecycle.py) with the exact prior and current extracted kits and a generated fixture directory. The actual source/GCC and image/Clang profiles passed 168 synthetic contract/mode combinations, six float controls, six inherited scalar+integer emitted-C parity checks, 24 negative type/worker controls and four incremental edit/restore sequences. Eight GCC/Clang native/forced-portable controls include guard-page range checks, late nonfinite read/write failure, zero allocation on invalid floating bit patterns, signed zero and subnormal bit preservation, and no retained blocks. RC100 upgrade, rollback and reselection passed for both profiles. The archive was generated twice and all five expected release files independently verified.

## Independent held-out application observations

Separate independently authored held-out f32 terrain and f64 survey recoding applications used ordinary binary input/output and an independent byte oracle; the raw held-out datasets and receipts are retained separately and are not part of this public synthetic fixture set. 408 pre-version native A/B correctness rows exercised 34 contracts across GCC/Clang and ordinary/typed/graph modes; the exact extracted source/image profiles additionally passed 204 independently held-out contract/mode combinations.

A prevalidates the bit domain then decodes/appends directly. B performed a single-pass staged decode/encode and discarded invalid temporary allocations; it passed all contracts but incurred extra staging on invalid values and was slower on several larger application cohorts. A was chosen for the stronger no-allocation-on-invalid contract and complete-app measurements, not a universal throughput claim.

The following are medians of 15 randomized paired complete native executable runs per compiler/workload/size, including actual input parsing and checked output. CPU is child user+system milliseconds; process peak RSS is not process-tree RSS or PSS. Separate timing rounds have different conditions and should not be cross-compared.

| Driver | Application | Size | RC100 scalar CPU ms | Selected bulk CPU ms | Bulk CPU change |
|---|---|---|---:|---:|---:|
| gcc | terrain f32 | small | 0.810 | 1.062 | +31.1% |
| gcc | terrain f32 | large | 3.596 | 3.424 | -4.8% |
| gcc | survey f64 | small | 0.904 | 0.900 | -0.4% |
| gcc | survey f64 | large | 5.995 | 3.966 | -33.8% |
| clang-19 | terrain f32 | small | 0.816 | 0.806 | -1.2% |
| clang-19 | terrain f32 | large | 3.076 | 2.698 | -12.3% |
| clang-19 | survey f64 | small | 0.762 | 0.718 | -5.8% |
| clang-19 | survey f64 | large | 3.873 | 4.285 | +10.6% |

Mixed gains and losses are expected: the small GCC f32 application and large Clang f64 application were slower with the bulk form. Keep the scalar API for individual fields and use the bulk API when its checked batch contract is appropriate.

| Driver | Application | Size | A CPU ms | B CPU ms | B CPU change |
|---|---|---|---:|---:|---:|
| gcc | terrain f32 | small | 0.820 | 0.832 | +1.5% |
| gcc | terrain f32 | large | 3.601 | 3.607 | +0.2% |
| gcc | survey f64 | small | 0.818 | 0.797 | -2.6% |
| gcc | survey f64 | large | 4.271 | 4.539 | +6.3% |
| clang-19 | terrain f32 | small | 0.824 | 0.821 | -0.4% |
| clang-19 | terrain f32 | large | 3.183 | 3.828 | +20.3% |
| clang-19 | survey f64 | small | 0.745 | 0.804 | +7.9% |
| clang-19 | survey f64 | large | 4.694 | 5.141 | +9.5% |

[Installed public synthetic receipt](installed-lifecycle.json) · [Native/portable control receipt](native-controls.json) · [Public frozen fixture manifest](frozen.json).
