# Signed-reading ledger

A small ordinary command-line application accepting a batch of whitespace-separated signed integers. It counts positive, negative and malformed readings, skips zero and ends at 99. It uses structured branches, loop control and explicitly scoped scratch allocations.

From this directory, with the installed Portal executable on PATH:

    portal compiler build main.portal -o ledger
    printf '0 bad -8 8 99 bad 8\n' > batch.txt
    ./ledger batch.txt

Expected output: `1 1 1`. The native conformance test in [qa/control-flow-native.py](../../qa/control-flow-native.py) exercises three compiler paths, including generated C with tracked arena ownership.

