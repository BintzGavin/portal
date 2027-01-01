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
