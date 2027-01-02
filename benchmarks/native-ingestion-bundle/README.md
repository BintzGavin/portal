# Native ingestion and checkpoint bundle benchmark

Two small but complete ordinary systems applications, separately implemented in
Portal and Blood. The frozen contract, deterministic inputs and independent
Python oracle are in this directory. Neither compiler nor standard library was
changed for the comparison.

* **Ingestion:** up to sixteen bounded regular files, four requested worker
  slots, strict ASCII signed integer lines, stable indexed results and no output
  until every shard succeeds.
* **Bundle inspector:** bounded binary checkpoint file, unsigned little-endian
  fields, non-overlapping contiguous payloads, distinct IDs, Adler32 validation
  and sorted output. The oracle uses Python's independent zlib.adler32.

These are synthetic trusted local workloads, not a production server, a
filesystem sandbox, a concurrent-files transaction or a security checksum.

## Reproduce offline

Prerequisites: Linux x86-64 GNU, Python 3.9+ (recorded CPython 3.12.16), local
GCC/strip, existing Portal **1.22.0-rc.67** and official Blood **0.0.30**
with its installed standard source pack, and a local Clang driver (recorded
19.1.7). The runner verifies frozen fixture manifests and exact authored hashes,
and fails instead of changing a fixture or fetching any missing dependency.

Run from the repository root with absolute paths to your existing installations:

    python3 benchmarks/native-ingestion-bundle/run.py \
      --portal /path/to/portal/bin/portal \
      --blood /path/to/blood \
      --blood-clang /path/to/clang \
      --out /tmp/native-ingestion-bundle-run

Use a fresh output directory. If your existing Blood standard pack requires a
specific HOME, add --blood-home /path/to/existing/home. --verify-only
runs one clean build per language/task, tests original and supplemental
fixtures for both unstripped and stripped binaries, and verifies non-regular
file rejection. --quick additionally runs three alternating runtime pairs.
The default is three alternating clean builds per task/language and 21
alternating runtime pairs per workload. --portal-cc selects another existing
C driver for an explicitly different configuration; default is GCC.

The runner generates all input bytes and oracle files in its own output
directory, copies authored sources before building, uses fresh local Blood
DB/cache directories under the system temporary directory (outside the source checkout; adjust TMPDIR if needed), requests Blood's local toolchain with offline mode,
uses one compiler job and sets BLOOD_THREADS=4 for runtime. Blood is built
with release O2 and LTO off; Portal is stock O2. No compiler cache bypass,
network install or model/provider calls. The runner needs no Python
dependencies. Linux wait4 measures native child CPU and peak RSS; sampled
process-tree RSS during build is summed and can double-count shared pages.
The OS cache is not flushed. Run on an idle machine for timing; small cases
are startup dominated. A timing run is allowed only after all its native
oracles pass.

## Recorded run

Portal source commit d869b3912a5ec2fb25451b6036407058937a2764 (RC67 stock
default); official Blood 0.0.30 #b47e811c. Exact toolchain/source inventories
and attempt history are in receipts/provenance.json. Raw sanitized timing
and correctness receipts are also included; no binaries, input databases or
large generated files are committed.

Both final implementations passed all 33 original fixture cases and four
additional edge cases, including exact 4 MiB and one-over binary limits,
and 12 actual file-kind negative invocations across both applications.
Twelve fresh native builds (three/task/language) reran original, supplemental
and wrong-argument cases for each unstripped and stripped binary: 468 exact
native invocations. Four worker slots were requested; sampled observations
showed five/six native threads for Portal/Blood, respectively. This does not
establish exact simultaneous file reads or cancellation guarantees.

Median clean build:

| App | Portal wall | Blood wall | Portal stripped | Blood stripped |
|---|---:|---:|---:|---:|
| Ingestion | 364 ms | 11,366 ms | 18,816 B | 424,344 B |
| Bundle inspector | 387 ms | 4,880 ms | 18,712 B | 162,200 B |

Median full process CPU time:

| Workload | Portal | Blood |
|---|---:|---:|
| Dense ingestion (264,000 lines across 12 files) | 3.91 ms | 5.76 ms |
| Skewed ingestion | 1.76 ms | 3.03 ms |
| Large binary (1,700 entries) | 12.77 ms | 10.02 ms |
| Exact 4 MiB binary | 19.26 ms | 15.44 ms |

Dense-ingestion wall time was almost tied (3.73 vs 3.55 ms); CPU includes
worker time and should not be confused with elapsed throughput. The large
binary inspector is genuinely faster in Blood, including a separate same
Clang-driver sensitivity check. Portal's clean builds and executable sizes
were substantially smaller in both tested apps. Portal first compiled its
bundle inspector but a valid input exposed the per-call read_chunk size
limit; an app-only correction used bounded chunk accumulation. Blood first
compiler checks flagged one missing scheduler capability and one unhandled
map lookup failure; app-only corrections resolved them. These are one
author's actual attempts, not a user usability study.

The core runner reproduces the final correctness and timing comparison.
Separate recorded compiler-driver sensitivity, thread observations and
checksum phase data are included as contextual local evidence, not claims
that every machine or invocation reproduces them. Both use stable trusted
local files; neither claims transactional reads against concurrent mutation.
This is not evidence of language-wide superiority. The checksums are
integrity diagnostics, not authentication or encryption.
