# Selective impact and native entry cases

`portal impact` builds a review over the project source and compiler profile. Without `--cases`, a passing result means only that selected native module tests passed. It does not verify command-line output, arguments, exit status or other behavior of the application entry.

Use an explicit project-relative case manifest with the same format as `portal test --cases FILE`. For example, from an existing graph-v1 project that contains `cases.json`:

```sh
portal impact --cases cases.json > review.json
portal impact --cases cases.json --expect "$(python3 -c 'import json; print(json.load(open("review.json"))["plan"])')" --run > result.json
portal impact --since result.json --cases cases.json --run
```

The review binds the exact case-file bytes, source, package pins and compiler profile. If you edit the case file or source after preview, the old plan is rejected. After a change, make a new preview. All requested entry cases run on each `--run`, even if no module test is selected; the entry runs from a temporary native build, not a stale retained executable.

- `selected-and-cases-passed`: selected module tests and every requested entry case passed.
- `cases-passed`: no module test was selected; every requested entry case passed.
- `failed`: a selected module test, entry compilation or entry case failed. The command returns nonzero.

`module_status` retains the existing module-only status. `entry_cases` lists the manifest path, SHA-256, entry executable SHA-256 when built, overall outcome and per-case results. Use `--cases` for an entry-only project whose manifest tests list is empty.

The command makes no retained build or source change. Use `portal test --cases FILE --keep-build` to retain the complete tested entry. These are explicit trusted native test processes, not a sandbox or a proof of arbitrary application behavior. Cases can depend on data outside the captured project sources, so keep other test inputs fixed; the compiler's plan does not capture arbitrary external state.
