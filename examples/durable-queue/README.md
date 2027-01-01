# Durable local FIFO mailbox

A small real command-line application that uses the native local file transaction API, not an in-memory queue. It persists submission and take receipts in one snapshot.

```sh
portal compiler build main.portal -o /tmp/mailbox
/tmp/mailbox /tmp/mailbox.data submit 101 42
/tmp/mailbox /tmp/mailbox.data submit 102 -7
/tmp/mailbox /tmp/mailbox.data count
# 2
/tmp/mailbox /tmp/mailbox.data take 201
# 101 42
/tmp/mailbox /tmp/mailbox.data take 201
# 101 42 (the original receipt; no second job removed)
/tmp/mailbox /tmp/mailbox.data take 202
# 102 -7
/tmp/mailbox /tmp/mailbox.data take 203
# 0 0 (empty; this result is also remembered)
```

IDs are positive signed integers; payloads are arbitrary signed integers. Submit and take IDs have independent namespaces. Repeating a submission with the same ID and payload returns the original receipt; a different payload is rejected. A repeated take never consumes another job, including an original empty take. If a response is lost, repeat the **same** request ID. The receipt, pending FIFO and completed outcomes survive process restart. The application validates the reconstructed history before writing and rejects malformed or contradictory entries.

The existing native `txn_open`, `txn_write`, and `txn_close` API serializes cooperating local processes with a stable sidecar lock, writes a temporary snapshot, syncs it, renames it and syncs the parent directory. An error after rename can mean the snapshot was published without full durability confirmation; retry with the same ID and inspect the saved result. The application emits success only after its commit and close checks.

This is an example of a durable local dequeue, **not** a distributed job execution system: dequeue does not guarantee processing of an external effect. Use the same private local data path, do not remove its lock, and do not edit the snapshot while writers run. The example retains at most 100,000 operations and reads the complete snapshot; it's not a large-scale or untrusted-input service. Production-scale queues need compaction, resource limits and workload-appropriate storage. No network lock semantics are claimed.

```sh
python3 -BS ../../qa/durable-queue.py
```

## Same actual workflow in Blood

The source under `blood/` implements the same local FIFO replay and duplicate-request behavior using Blood 0.0.28's native map, file lock and durable atomic file APIs. Both applications produced byte-identical snapshots, and a 91-operation run alternated between the two compiled programs on the very same file. The existing independent Python model, 160 concurrent subprocess operations and 11 damaged-history checks were run against **each** executable before measurement.

Reproduce the comparison using an explicit Portal executable, official Blood executable and the same Clang binary:

```sh
python3 -BS compare.py /path/to/portal /path/to/blood /path/to/clang
```

Observed on one x86-64 Linux cloud host, both Clang 19.1.7 O2, Blood 0.0.28 (#de7e0ab5), Portal 1.22.0-rc.11:

| Measurement | Portal | Blood |
|---|---:|---:|
| Complete stripped executable | 26,944 B | 188,992 B |
| Fresh local build median (3) | 900 ms | 2,171 ms |
| Unchanged direct build median (3) | 803 ms | 6.36 ms |
| 91 sequential queue calls median (3) | 86.9 ms | 104.1 ms |
| Read/count 100 records median (7) | 0.86 ms | 1.07 ms |
| Read/count 1,000 records median (7) | 1.11 ms | 1.29 ms |
| Read/count 10,000 records median (7) | 8.05 ms | 4.45 ms |
| Read/count 50,000 records median (7) | 19.60 ms | 15.25 ms |

The raw samples and exact version outputs are in `results.json`. This is local process startup plus real filesystem operations, not CPU-only throughput or power-loss testing. Both use a sidecar lock, exclusive temporary file, sync, atomic rename and parent sync, with mode 0600 for new snapshots. Normal successful operations and invalid histories are compared; I/O failures are not fault-injected and the programs' error codes, diagnostics and final lock-close behavior differ. Both read the complete snapshot. Portal's current maps use string keys; Blood uses native integer keys, so the larger-history comparison includes representation and library costs as well as generated code. Neither compiler wins every category. The benchmark does not establish general language superiority.

For the RC12 native integer-key version, build `integer-keys.portal`. The original source and RC11 measurements above remain unchanged. A new cross-application comparison of both Portal representations and Blood lives in [numeric-counters](../numeric-counters/README.md).
