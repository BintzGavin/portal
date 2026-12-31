# Working on Portal

Portal is a general-purpose native systems language for agent-driven development. Treat the source kit as the current implementation, not generated binaries.

Install from the [canonical Portal source repository](https://github.com/BintzGavin/portal). The [PyPI package `portal`](https://pypi.org/project/portal/) is a separate Python project.

## Get to a runnable baseline

- Follow [the source kit README](kit/README.md) and [getting started](kit/compiler/bundle/docs/PORTAL-GETTING-STARTED.md). Use a dedicated installation directory and the absolute `current/bin/portal` executable from that installation.
- Record the actual `portal --version --json`, `portal support --cc gcc`, and the install doctor's result. Check [the supported host profile](kit/compiler/bundle/docs/SUPPORT.md); a successful local test on a different platform is not a new supported platform.
- Run the project's native tests and a real entry program before changing behavior. Use disposable work directories, not production data.

## Make a change

- Locate the relevant symbols with `portal api` and direct callers with `portal callers`; consult the local command help and [the project walkthrough](kit/compiler/bundle/docs/PORTAL-GETTING-STARTED.md). Keep the project lock and vendored sources consistent.
- Use [selective impact and entry cases](kit/compiler/bundle/docs/IMPACT.md) before and after an edit. Bind actual `--cases` and any declared relative `--fixture` files, retain the revision-bound plan, and use a new review after source or fixture changes.
- Module tests alone do not establish entry behavior. Use actual cases or native program execution to check output, exit status and relevant state. Fixture copies isolate declared relative case data; they are not an OS sandbox.
- Put tests in source, not generated `.portal/` artifacts. Preserve the [Unicode notices](kit/compiler/bundle/docs/NOTICES.md). Report measured outcomes, failing or unrun checks, and exact source/toolchain identity. Prefer general improvements over workload-specific tuning.
