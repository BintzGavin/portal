# Native range scan

Count and sum nonzero signed integer samples, skip malformed samples, and stop at the sentinel 99. `for i in range(0, length(samples))` evaluates both bounds once, binds an immutable index at each iteration, and exits or continues with normal lexical cleanup.

From this directory, using the installed Portal RC6 or later:

    portal test --cases cases.json --fixture fixtures/samples.txt --fixture fixtures/stop.txt --keep-build
    .portal/bin/range_scan fixtures/samples.txt

Expected output: `2 2 1`. From the repo root, `python3 -B qa/range-native.py` checks range semantics against a separate Python oracle, signed 64-bit extremes, nested loops and memory cleanup.
