# Numeric counters

Aggregate signed integer measurement deltas by signed integer sensor identifier. Every valid i64, including zero and negative IDs, can be a key. Rows with a malformed number or overflowing addition are rejected; the last accepted total remains. Output is ordered by signed numeric ID.

```sh
portal compiler build main.portal -o /tmp/counters
printf '9 7 -3 4 9 -5 0 10 9 bad\n' >/tmp/counters.data
/tmp/counters /tmp/counters.data
# -3 4
# 0 10
# 9 2
# rejected 1
```

The integer map avoids decimal-string key conversions and does not reserve any integer pattern to mark empty entries. The output uses a sorted snapshot of keys.

## General integer-map application comparison

`string-keys.portal` is an equivalent implementation using Portal's existing string-key dictionary: it converts signed IDs to decimal strings, remembers accepted numeric keys, then sorts those keys numerically. The main implementation uses the new native signed integer dictionary.

The comparison also builds the existing durable FIFO example with both key representations (`../durable-queue/main.portal` and `integer-keys.portal`) and the same official Blood 0.0.28 implementation. The compiler is identical for both Portal programs, RC12 with Clang 19.1.7 O2. No compiler changes were made during the comparison.

```sh
python3 -BS compare.py /path/to/portal /path/to/blood /path/to/clang
```

Each executable's output was checked against independent expected results. All three queue applications passed the same existing independent model, concurrent process and damaged-history suite, plus a 91-operation run alternating between binaries on one shared durable snapshot.

Observed median elapsed time, seven alternating native invocations per size:

| Numeric counter rows | Unique IDs observed | String keys | Integer keys |
|---:|---:|---:|---:|
| 1,000 | 100 | 1.05 ms | 0.85 ms |
| 50,000 | 5,000 | 13.07 ms | 7.82 ms |
| 50,000 | 31,623 | 24.77 ms | 17.71 ms |
| 200,000 | 20,000 | 53.40 ms | 26.92 ms |

| Queue history records | Portal string keys | Portal integer keys | Blood integer keys |
|---:|---:|---:|---:|
| 100 | 0.805 ms | 0.817 ms | 0.978 ms |
| 1,000 | 0.969 ms | 1.051 ms | 1.138 ms |
| 10,000 | 3.068 ms | 2.686 ms | 2.492 ms |
| 50,000 | 14.280 ms | 9.839 ms | 8.469 ms |

Complete stripped counter executables were 18,696 bytes in both representations. Queue executables were 26,944 bytes (Portal string), 26,936 bytes (Portal integer), 188,992 bytes (Blood). Raw samples, exact compiler identities and full scope are in `results.json`. All elapsed measurements include native process startup and file I/O on a warm OS cache. These are ordinary applications, not CPU-only map microbenchmarks, and the counter comparison includes different key-enumeration choices. Blood remains faster on the larger queue reads in this cohort. No application memory or universal speed claim is made.
