# Share a module with another project

Use `portal package` to give a library its own version. A receiver can pin it with the existing offline package commands. For a whole project with its tests, use [portal pack](WORKFLOWS.md). For a registry whose dependency edges are declared manually, use `portal graph`.

## Make and consume a library

Start in an empty directory with Portal on PATH.

    portal --edition graph-v1 new toolkit
    portal --project toolkit test
    portal package --project toolkit --entry src/calc.portal --version 1.0.0 --list
    portal package --project toolkit --entry src/calc.portal --version 1.0.0 --out toolkit-1
    portal --edition graph-v1 new counter
    portal --project counter add toolkit-1 --alias toolbox

Replace counter/src/main.portal with this program.

    use "pkg:toolbox" as math;
    fn main()->i64 {print_i64(math::twice(15));return 0;}

Run `portal --project counter run`. Expect 30. Consumers should test their own calls, including any generic instantiations. After edits, export with a fresh version and directory, then use `portal --project counter update toolbox toolkit-2` and rerun your tests. Keep older exports for rollback. Use --name to override the project name.

## What travels

Choose a project-relative public module in a graph-v1 project without native bindings. The compiler follows module imports and checks a temporary consumer before and after relocation. The output contains the reachable local modules and private copies of the reachable pinned sources. Only local import strings needing relocation change. The receiver does not need matching aliases or a registry. Separate copies have separate nominal types. Keep private dependency types out of shared interfaces when clients need type interoperability.

Review --list for source hashes and pins. The same information is saved as PORTAL-ORIGINS.json. This review file is neither pinned nor copied by add. The package identity covers its manifest and listed sources. Keep notices and redistribution permissions separately. Test the actual recipient, especially when using generic bodies whose checks depend on a call. The compiler never runs your application during export.

Keep the project and SDK stable. Use trusted local sources and a fresh directory outside both trees, with one writer. Broken pins anywhere in the project can block export. No implicit update, publication, signing or concurrent edit guarantee is provided.

## Find affected callers before changing a function

    portal callers --project counter twice
    portal callers --project counter twice --format compact
    portal --project counter check --diagnostics json

Callers follows the graph-v1 entry and test imports, including pinned packages. Give a function name, public or private. If definitions share a name, supply --module with the exact project-relative path shown. The text view names each enclosing function and call location. JSON and compact add source digests, half-open identifier byte ranges, one-based Unicode line and column positions and the entry or test roots that include each site. Recheck the digest before using an offset to edit a file. The command never edits files.

A direct call is a source reference resolved to that named function. Calls inside a lambda appear under the enclosing function. Templates and unused branches can contribute sites. Indirect dispatch and passing a callback as a value do not. Files outside the entry and test graph are excluded. Use check and test separately for type checking and behavior. This first version uses the explicit module resolver, excludes local native bindings and does not cover single-file enum programs. Status 2 means missing or ambiguous, 1 means analysis failed.

Project checks can now pinpoint unresolved local identifiers and suggest a unique nearby spelling. Suggestions are hints. For a compiler-checked proposed repair, review the output of portal assist.
