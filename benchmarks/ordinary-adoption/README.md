# Two ordinary native applications: Portal and Blood

Reproducible synthetic catalog diff CLI and revisioned JSON-lines worker, with the same predeclared functional contract and independent Python oracle. Both final original implementations are included unchanged; no compiler modifications or third-party compiler/standard-library code is bundled. The Blood comparator uses its own separately installed standard pack.

## Reproduce

Linux, Python 3 plus existing psutil, installed stock Portal and Blood, GCC, Clang and GNU strip. No downloads or auto-install. The Blood home must already contain its compatible installed standard pack. Use a fresh output directory; generated fixtures, receipts and executables stay there, outside this source bundle.

```sh
python3 run.py --portal /absolute/path/to/portal \
  --blood /absolute/path/to/blood --gcc /usr/bin/gcc \
  --clang /absolute/path/to/clang --strip /usr/bin/strip \
  --blood-home /absolute/path/to/prepared/blood-home \
  --out /absolute/path/to/new-output
```

The runner regenerates deterministic synthetic inputs and verifies exact original fixture hashes before compilation. Three separately built artifacts per app and language are checked unstripped and stripped against each complete app contract. Final binaries are tested for wrong invocation, live responses before EOF, malformed UTF-8/Unicode and bounded-frame behavior. Build measurements sample summed process-tree RSS (shared pages can be counted more than once); runtime measurements use native child wait4 RSS. Timing includes process startup, input, parsing and output; outputs are checked separately then discarded for timing. No OS-cache flush, warm-retained builds or network access requested. The runner selects Blood offline/local compiler flags, O2, LTO off and fresh local cache/database; Portal uses explicit GCC O2. The caller owns installed tools and their environment.

## Recorded local study

Recorded with stock Portal RC64 e3ea34cb5669055053c1256e31743b99498ab48e, Blood 0.0.30 (#b47e811c, store #0a10e4f8), GCC 14.2.0 and Clang 19.1.7 on Linux. Both final implementations passed 32 native case/invocation runs, 180 clean-built/stripped oracle runs, 29 live requests per language (28 before EOF) and 14 supplemental frames each. Source sizes: catalog 2651/2665 bytes; worker 2368/3549 bytes (Portal/Blood; Blood package descriptors additionally required). These are supplied implementations, not a general developer productivity measure.

## Actual paired measurements

Three independent direct builds each app/language, fresh output files, Blood
fresh local cache and database, installed standard pack retained, offline.
Portal default GCC optimized build; Blood pinned local Clang backend, O2 release
LTO off. No OS-cache flush or warm-retained-cache claim. Sampled build process
tree RSS may double count shared pages. Exact stripped executable bytes:

| App | Portal fresh wall ms | Blood fresh wall ms | Portal build RSS MiB | Blood build RSS MiB | Portal bytes | Blood bytes |
|---|---:|---:|---:|---:|---:|---:|
| Catalog | 488.14 | 7510.75 | 61.6 | 195.7 | 22,816 | 215,448 |
| Worker | 686.08 | 12323.21 | 66.3 | 270.2 | 26,864 | 371,096 |

15 alternating native executions per language/workload (120 total), whole
process including actual parsing, state changes, input and generated output.
Output separately oracle-verified, discarded during timing. Child max RSS from
wait4. Small workloads are startup dominated:

| Workload | Portal wall ms | Blood wall ms | Portal CPU ms | Blood CPU ms | Portal RSS KiB | Blood RSS KiB |
|---|---:|---:|---:|---:|---:|---:|
| Catalog 27 | 1.60 | 1.80 | 0.77 | 0.86 | 640 | 936 |
| Catalog 13,079 | 21.52 | 10.97 | 20.41 | 9.69 | 7808 | 4768 |
| Worker 29 | 1.61 | 1.81 | 0.70 | 0.88 | 512 | 1068 |
| Worker 12,007 | 12.81 | 12.44 | 11.36 | 11.30 | 640 | 1068 |

Portal loses the large catalog CPU/time and runtime memory comparison; worker
throughput approximately even. Portal has much smaller stripped binaries and
faster fresh builds on these tasks. Output strategies differ: Blood catalog
builds one text buffer; Portal uses buffered print. No isolated compiler or
universal language claim. Warm Blood retained builds were not measured.


Historical receipts in `recorded/` contain actual samples, status and native output hashes; successful build stdout/stderr fields are omitted to avoid workstation path disclosure. New runs produce new receipts and may differ in timings or executable hashes.

Scope: local trusted finite applications, not production server/security claims. No authentication, concurrency, persistence, eviction or filesystem sandbox; worker tombstones grow with unique keys. Rust was not installed. The final programs differ in output strategies; no isolated compiler or language-wide superiority is established.
