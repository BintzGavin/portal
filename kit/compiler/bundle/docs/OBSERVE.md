# Observe actual native function entries

Use the explicit command to see which authored, concrete named functions entered during a real native application case.

```sh
portal observe --project ./inventory --mode typed --cases cases.json
```

Use a normal existing project manifest and an explicit project-relative version-1 case manifest. Example:

```json
{"version":1,"cases":[{"name":"positive","args":["7"],"exit":0,"stdout":"14","stderr":""}]}
```

Choose ordinary, typed or graph mode explicitly. Observe compiles one monolithic native entry from a checked source snapshot in a temporary location, runs the trusted case in a fresh empty working directory, and compares the actual exit and streams to the supplied expectations. The report binds the exact input files, case bytes, verified SDK manifest, selected C driver binary, optimization and emitted C/native executable to its plan. Each authored row contains a source-relative path, start line/column and concrete compiler identity; two type specializations may share a source location. Generated callable helpers and unlocated functions are explicitly excluded.

Each completed case contains entry counts in the same index order as `functions`. A zero means a function was not entered in that observation, not that it is unreachable. A panic, timeout, incomplete transport or other abnormal termination has `evidence: "incomplete"` and `counts: null`; an ordinary nonzero exit can still have complete evidence. The command returns nonzero if any case fails its expected output/exit or lacks complete evidence. It leaves the normal compiler and executable behavior unchanged when not invoked. Observation adds counters to the explicitly built native executable and is not a performance benchmark.

This is a source-emitter developer tool for trusted Linux x86-64 GNU native projects without foreign bindings or live policy modules. It does not sandbox native code, preserve arbitrary fixture files, instrument statements/branches, certify coverage completeness, or authorize deleting unobserved code. Use the separately checked static impact and caller reports to explore potential dependencies. Do not use observations as proof that a change is safe.
