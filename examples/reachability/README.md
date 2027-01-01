# Reachability and minimum hop count

Read a directed graph from JSON and report the fewest edges from the start node to every node. Unreachable vertices are -1. This is a native breadth-first traversal, using the general-purpose FIFO source package, grouped adjacency, checked input and typed JSON. No application-specific compiler optimization is involved.

    portal package-check
    portal build
    printf '%s\n' '{"nodes":4,"start":0,"edges":[{"source":0,"target":1},{"source":1,"target":2}]}' > graph.json
    .portal/bin/reachability graph.json
    # [0,1,2,-1]
    python3 -B check.py

The independent Python deque oracle covers 13 graphs including cycles, repeated edges, disconnected nodes and a wide frontier with 18,000 vertices, plus three malformed controls. GCC 14.2 and Clang 19.1 both passed on Linux x86-64 with installed RC13. The package itself is covered by `qa/fifo-native.py` across ordinary, graph and callable compiler paths, with seeded integer sequences, invalid alias controls, reusable Unicode records and native UBSan/tracked cleanup.

This qualifies bounded reachability, not a general graph performance claim.
