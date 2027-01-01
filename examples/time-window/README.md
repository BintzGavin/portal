# Count sensor readings in time windows

Read a JSON file of timestamped sensor records and half-open query windows. This program returns one count for every requested window. It sorts the records once, then uses the generic projected-key search package for each window's two boundaries. Duplicate timestamps are preserved. A reversed window is rejected.

    portal package-check
    portal build
    printf '%s\n' '{"readings":[{"timestamp":10,"sensor":"x"},{"timestamp":5,"sensor":"y"},{"timestamp":10,"sensor":"z"}],"windows":[{"from":5,"until":10},{"from":10,"until":11}]}' > request.json
    .portal/bin/time-window request.json
    # [1,2]
    python3 -B check.py

The independent Python oracle checks unsorted inputs, signed extremes, duplicates, empty ranges, 11 datasets up to 12,500 rows, 1,694 query answers and three invalid controls. Native graph-v1 and callable search qualification uses 20,400 exact bound pairs, ascending and descending, with retained Unicode record payloads. The algorithm makes logarithmically many key comparisons per bound; loading, sorting and serializing the file are separate costs.

Run `python3 -B compare.py /path/to/portal` to compare that full application against a matching version that linearly scans the sorted vector for each window. The [recorded local result](results.json) uses seven alternating runs per algorithm with identical inputs, sorting, decoding, encoding and independent output checks. At 12,500 records and 1,000 windows, native median process time was 11.26 ms using binary bounds versus 21.52 ms using scans. For the smallest case (100 records, 40 windows), scans were faster in this run. These are local algorithm measurements, not a compiler or cross-language comparison.
