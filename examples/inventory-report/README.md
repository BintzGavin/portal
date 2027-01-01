# Read an existing inventory ledger

A native report groups signed movement deltas by item for a caller-supplied location and half-open time window. It uses an existing SQLite database, bound parameters and one prepared query. The read-only open mode protects the main database from SQL writes and refuses to create a missing database. It accepts a trusted ordinary local file path, not a SQLite URI.

```sql
CREATE TABLE movement(sku INTEGER,location TEXT,ts INTEGER,delta INTEGER);
CREATE INDEX movement_window ON movement(location,ts,sku);
INSERT INTO movement VALUES(12,'west',50,4),(12,'west',70,-1);
```

Create this table in a disposable SQLite database using an ordinary SQLite client. Build the native report and query it:

```sh
portal compiler build main.portal --opt O2 -o /tmp/inventory-report
/tmp/inventory-report /path/to/inventory.db west 0 100
# 12 3 2
```

Columns: item ID, net quantity and count of movements. The query uses SQLite's integer SUM; an overflow or incompatible dynamic column type fails rather than producing a successful report.

```sh
python3 -B ../../qa/sqlite-open-mode.py
```

## Compare with Blood and C

The installed official Blood distribution's first-party SQL packages could not resolve offline. These checked-in alternatives therefore use the same native SQLite library as Portal, not Blood's first-party SQLite implementation. The Blood application uses normal Blood loop and output code and a thin C ABI binding; the C baseline uses the same binding. No application query logic is in the bridge. All binaries use the system SQLite runtime, linked dynamically.

```sh
python3 -B compare.py /path/to/portal /path/to/blood /path/to/clang /path/to/libsqlite3.so.0
```

On a host without the development linker symlink, the test stages a temporary copy of the already-installed system library as `libsqlite3.so` and points the Blood linker at it. The actual executable links the original runtime SONAME. No external downloads, copied libraries or binaries are included in this repository.

The reproducible workload freezes 0, 100, 10,000, 100,000 and 500,000 movement rows and independent Python dictionary answers before building. Every binary uses the same database and query. It verifies all 25 positive cases, seven invalid inputs, no accidental database creation, and byte-identical database files. Timing includes native invocation, SQLite reads and output; the OS file cache is warm. Measure three fresh/direct repeats and seven alternating query runs per input size. The Blood FFI route is not a claim about its separate SQL package or compiler in general.

## Observed January 1, 2027 UTC

Exact installed Portal RC16, official Blood 0.0.28 via local FFI, and C, built with Clang 19.1.7 O2 against the same host SQLite 3.46.1 library. [Recorded final samples](results.json).

| Input rows | Portal | Blood FFI | C |
| ---: | ---: | ---: | ---: |
| 100 | 6.28 ms | 4.82 ms | 6.45 ms |
| 10,000 | 6.72 ms | 10.11 ms | 7.28 ms |
| 100,000 | 60.81 ms | 75.04 ms | 62.51 ms |
| 500,000 | 442.18 ms | 397.39 ms | 447.36 ms |

All 75 positive and 21 negative application executions passed against the independent Python oracle; database bytes stayed unchanged. Runtime includes query execution by the same external library, so this is a whole-application result. Portal and C are close, and Blood FFI is faster at the smallest and largest measured sizes. The [initial candidate run](prototype-results.json) produced different short-duration timings and had Portal ahead of Blood FFI at 500,000 rows; the shared environment has material variance.

| Measure | Portal | Blood FFI | C |
| --- | ---: | ---: | ---: |
| Complete stripped bytes | 14,656 | 120,976 | 14,656 |
| Fresh build median | 573 ms | 1,674 ms | 220 ms |
| Direct repeat build median | 741 ms | 13.33 ms | 269 ms |

The Portal application is 1,256 source bytes using its built-in driver API. Blood's application is 1,668 bytes plus a 2,630-byte C bridge and 197-byte manifest. The C reference is 1,571 bytes plus the same bridge. These source counts exclude the pre-existing compiler, runtime and system database library; an available higher-level Blood SQL package may change the comparison. All three dynamically require libc and libsqlite3. No blanket language, compiler or database-engine performance claim follows.
