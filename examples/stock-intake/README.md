# Stock intake and archival workflow

A small, ordinary native application: read a named stable input batch, aggregate
positive signed quantities by SKU with checked arithmetic, emit a sorted report,
and archive the original file without overwriting an existing decision.
Malformed batches are moved to a rejection folder; missing, nonregular,
oversize or conflicted inputs fail without changing the destination.

This example compares independently authored Portal and Blood 0.0.30
implementations, not their compilers or languages in general. Portal RC28
adds explicit descriptor-relative namespace moves; Blood uses its sorted map,
bounded regular-file reader and a direct local libc renameat2 binding. The
Portal implementation uses metadata followed by an ordinary read, rather than
an opened-descriptor bounded read. Both use trusted, stable local input
directories for this comparison. Do not infer identical guarantees against
concurrent mutation, symlink replacement or dynamic libraries.

The independent Python oracle covers 36 actual runs, including 23 valid
cases (up to 10,000 records), seven malformed/overflow cases, and six
rejected access/collision cases. Each successful report and archived byte
sequence is checked exactly. The tested source data is generated locally.

## Run
Compile the Portal source with the pinned SDK's ordinary compiler:
```sh
portal compiler build stock.portal -o stock-portal
python3 -B oracle.py stock-portal
```

Build Blood with the official [0.0.30 release](https://github.com/anomalyco/blood/releases/tag/v0.0.30)
at an explicitly selected local installation; no dependency fetching is required
by this sample:
```sh
cd blood
BLOOD_TOOLCHAIN=local BLOOD_OFFLINE=1 blood build -o ../stock-blood
cd ..
python3 -B oracle.py stock-blood
```

For a fair output-size check, copy and strip both executable files with the
same host tool. These are local Linux x86-64 GNU native results.

## Observations
Both Portal GCC / Clang and Blood passed all 36 identical oracle cases.
Source sizes were 1,626 Portal bytes and 2,587 Blood bytes including the
package descriptor. Stripped native program sizes were 18,744 / 22,848
Portal bytes (GCC / Clang), versus 223,640 Blood bytes.

Three alternating fresh build samples on an otherwise active shared cloud host,
using Clang 19 for both comparable paths and a fresh Blood cache per run,
had medians of 1.990 s for Portal and 4.611 s for Blood. Twelve rotating
fresh invocations of a 10,000-record batch measured wall-clock medians of
3.282 ms (Portal GCC), 3.757 ms (Portal Clang), and 4.427 ms (Blood).
Individual runtime ranges overlapped considerably. This is evidence of a
smaller program and faster fresh compilation in this workload, not a general
runtime or memory claim. The Blood standard library offers the bounded
regular-file read and sorted map used in its implementation.

All data and examples are original synthetic test inputs; no competitor
binary, source distribution, credentials, or external service is included.
