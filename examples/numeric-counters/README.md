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
