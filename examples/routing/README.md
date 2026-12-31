# Routing over a directed weighted graph

A small native command-line application for ordinary shortest-path queries. It reads a JSON file of directed edges, accepts nonnegative costs, and writes the shortest distance from the start to every node. Unreachable nodes are `-1`. The application uses typed JSON decoding, immutable nested arrays, grouped adjacency, mutable vectors, a generic priority queue from a pinned standard-library package, checked results, native file I/O and JSON encoding. No application-specific compiler optimization or native dependency is needed.

The checked-in lock and vendored priority package are pinned. With `portal` installed from the source kit, set `P` to the absolute installed launcher (as in the root README), then run from this example in a writable copy:

```sh
"$P" package-check
"$P" build
printf '%s\n' '{"nodes":3,"start":0,"edges":[{"source":0,"target":1,"cost":9},{"source":0,"target":2,"cost":1},{"source":2,"target":1,"cost":2}]}' > network.json
.portal/bin/route network.json
python3 check.py
```

Expected example output: `[0,3,1]`.

Portal 1.22.0-rc.2 also binds the exact file inputs to a selective impact review, then executes the native entry against isolated per-case fixture copies:

```sh
"$P" impact --cases cases.json --fixture fixtures/network.json > review.json
"$P" impact --cases cases.json --fixture fixtures/network.json --expect "$(python3 -c 'import json; print(json.load(open("review.json"))["plan"])')" --run
```

Modify the route input and the old reviewed plan is rejected. Make a new preview before running the changed fixture.

The test uses a separate Python heap-based oracle and checks both small fixed cases and generated graphs, invalid input, and process exit codes. The first 15 expected cases were fixed before implementation; larger inputs and other exit cases were added afterward. This is application coverage, not a general comparative language benchmark. It records end-to-end process timings including input parsing and output, not just the routing loop.

The input must be a trusted regular JSON file with 1–10,000 nodes addressed by zero-based indices, an in-range starting node, and costs between 0 and 1,000,000,000. Duplicate and zero-cost edges are supported. Negative costs are rejected. The compiler's existing array, JSON and memory limits apply. This implementation computes costs rather than reconstructing routes; it is a local CLI, not a routing service. The algorithm uses a binary heap and a sparse adjacency list.
