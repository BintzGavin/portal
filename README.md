# Portal

**A general-purpose native systems language designed for agent-driven development.**

When writing code gets cheaper, the hard part becomes knowing which code should exist. Understanding the impact of an edit, rebuilding the right pieces, exercising the actual software and finding the best approach still takes work.

Portal is designed to make that feedback loop shorter. It compiles to native code and gives developers tools for explicit effects, reusable packages, precise diagnostics and evidence about which parts of a program changed.

The checked-in [route planner](examples/routing) compares native results against an independent oracle. An agent can use `portal impact` to bind source, a case manifest and fixture bytes to a reviewed plan, then reject that plan if any of them change before execution. Portal treats that feedback loop as part of the development workflow.

**[Documentation](https://janus-portal-docs.vercel.app/portal/quickstart/) · [Language guide](kit/compiler/bundle/docs/PORTAL-GETTING-STARTED.md) · [Impact and testing](kit/compiler/bundle/docs/IMPACT.md) · [Read the essay](https://gavinbintz.dev/blog/what-if-we-could-branch-running-software/)**

[Janus](https://github.com/BintzGavin/janus) is the companion execution coordinator for comparing alternatives against application-owned state, before applying a change.

## Get started

Install the source developer kit on a supported Linux x86-64 GNU host with Python and GCC:

```sh
git clone https://github.com/BintzGavin/portal.git
cd portal/kit
SDK=$(mktemp -d)/portal-sdk
python3 -B install.py "$SDK" --doctor
python3 -B install.py "$SDK" --verify
P="$SDK/current/bin/portal"
"$P" --version
```

Use a dedicated persistent directory if you want to retain your installation. Create a graph project, run its tests and compile a native executable:

```sh
"$P" --edition graph-v1 new hello
cd hello
"$P" test
"$P" build
.portal/bin/hello
```

See [supported environments](kit/compiler/bundle/docs/SUPPORT.md) and [installation and release operations](kit/RELEASE.md) for toolchain requirements, offline packaging, upgrades and rollback. The PyPI package named `portal` is an unrelated project.

## What you can build

Portal is a general-purpose native language. Explore the checked-in applications:

- [Weighted route planner](examples/routing), with an independent correctness oracle.
- [PCM WAV metadata inspector](examples/wavinfo), with checked binary parsing and sparse file I/O.
- [Read-only SQLite inventory report](examples/inventory-report), with bound SQL parameters and explicit access modes.
- [Directory-inventory utility](examples/tree-inventory), with the same application implemented in Portal and Blood.

The language includes typed collections, checked numeric operations, immutable byte strings, explicit failure handling and native facilities for file processing. See [text and binary encodings](kit/compiler/bundle/docs/TEXT.md), [SQLite](kit/compiler/bundle/docs/SQLITE.md), and [native workflows](kit/compiler/bundle/docs/WORKFLOWS.md) for the corresponding APIs.

## Develop with feedback

Use [caller discovery](kit/compiler/bundle/docs/PACKAGE.md) and [selective native test cases](kit/compiler/bundle/docs/IMPACT.md) to understand what an edit affects and validate it against actual behavior. [Cached builds](kit/compiler/bundle/docs/CACHED-BUILD.md) reuse verified unchanged executables, and retained sessions can compile affected roots in parallel. Serial compilation is the default.

Existing C libraries can be brought into trusted native projects through [explicit prepared bindings](kit/compiler/bundle/docs/WORKFLOWS.md). For example, a supported GNU graph project can prepare and verify its installed dependencies before building:

```sh
"$P" native prepare --project "$PWD" --spec native-spec.json --out prepared
"$P" native verify --project "$PWD" --receipt prepared/receipt.json
"$P" compiler --edition graph-v1 build main.portal --source-root "$PWD" \
  --native-receipt prepared/receipt.json -o app
```

The workflow guide explains static and optional shared linking, host dependency requirements and supported build boundaries.

## Portal + Janus

[Blood](https://github.com/anomalyco/blood) explores how to make native development fast for agents. [Rattle](https://github.com/anthropics/rattle) explores proving that agent-written code meets its specification. Portal and [Janus](https://github.com/BintzGavin/janus) tackle another part of this problem: reducing the cost of finding better solutions.

Portal gives agents revision-bound evidence about their code. Janus lets them explore the possible consequences of different implementations against the same application state. Use Portal to build ordinary native programs. Use Janus when you need to compare competing application behaviors before applying a change.

They're independent tools built to work together. The [Portal client example](https://github.com/BintzGavin/janus/tree/main/examples/portal-client) demonstrates that integration, and the [Janus Compose guide](https://github.com/BintzGavin/janus/blob/main/COMPOSE.md) explains how to run your own experiments.

[Janus documentation](https://janus-portal-docs.vercel.app/janus/quickstart/) · [Janus repository](https://github.com/BintzGavin/janus) · [Portal documentation](https://janus-portal-docs.vercel.app/portal/quickstart/)

## Documentation

- [Language and developer guide](kit/compiler/bundle/docs/PORTAL-GETTING-STARTED.md)
- [Build and native workflows](kit/compiler/bundle/docs/WORKFLOWS.md)
- [Impact and selective validation](kit/compiler/bundle/docs/IMPACT.md), [cached builds](kit/compiler/bundle/docs/CACHED-BUILD.md)
- [Supported environments](kit/compiler/bundle/docs/SUPPORT.md) and [release operations](kit/RELEASE.md)
- [Release qualification and history](RELEASE-QUALIFICATION.md)

## License

[Apache 2.0](LICENSE). Bundled Unicode data retains its separate notices; see [notices](NOTICE) and [dependencies](kit/DEPENDENCIES.json).
