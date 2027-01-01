# Checked stock total

Read whitespace-separated signed decimal stock movements. The program reports the running total, accepted count and rejected count. Invalid or overflowing rows are rejected; subsequent valid movements continue from the last accepted total.

```sh
portal compiler build main.portal -o /tmp/checked-total
printf '9223372036854775807 1 -5 3 bad\n' >/tmp/movements
/tmp/checked-total /tmp/movements
# 9223372036854775805 3 2
```

This deliberately uses recoverable integer arithmetic rather than unchecked wrapping or aborting on an input-domain error. For huge data files, use the chunked reader APIs rather than this small complete-file example.
