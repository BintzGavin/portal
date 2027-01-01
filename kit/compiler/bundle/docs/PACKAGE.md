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

For a coordinated change covering multiple functions, use `portal callers --project counter --batch twice total validate --format compact`. Resolve one to 32 distinct names in one captured project revision. Each `results` row has the same meaning as a single-name report, in requested order; the envelope carries the shared revision digest. `--module` is a common exact declaration path filter. Exit 2 means any requested name is missing or ambiguous; 1 means analysis failed. No partial result is emitted after a failed source capture. Each batch name must be an ordinary unqualified identifier of at most 256 ASCII characters; malformed, repeated or qualified names are rejected before source capture without a partial report.

A direct call is a source reference resolved to that named function. Calls inside a lambda appear under the enclosing function. Templates and unused branches can contribute sites. Indirect dispatch and passing a callback as a value do not. Files outside the entry and test graph are excluded. Use check and test separately for type checking and behavior. The command uses the explicit module resolver and excludes local native bindings. Status 2 means missing or ambiguous, 1 means analysis failed.

Project checks can now pinpoint unresolved local identifiers and suggest a unique nearby spelling. Suggestions are hints. For a compiler-checked proposed repair, review the output of portal assist.


## Export an enum from a module

An alias can refer to the nominal type and its variants, including exhaustive match arms:

```portal
// jobs.portal
pub enum Status { Queued; Done; }
```

```portal
use "jobs.portal" as jobs;
fn main()->i64{
  let status:jobs::Status=jobs::Status::Queued;
  match status{
    jobs::Status::Queued{return 0;}
    jobs::Status::Done{return 1;}
  }
}
```

Variants of non-public enums are private to their declaring module. Enums from distinct modules remain different nominal types even when their names or variants coincide. Two aliases for the same module resolve to the same identity. Flat-source `Status::Queued` syntax and the existing enum value representation are unchanged.

Imported enums may be used in ordinary typed declarations, function parameters/results and matches. Ordinary public record fields may also contain imported payload enums (including nested ordinary records); named functions return the active owned payload safely across an arena. See [ordinary records containing outcomes](PAYLOAD-ENUMS.md#ordinary-records-containing-outcomes) for preserved container/foreign exclusions. Local Portal callable signatures may now include nominal enums directly and within owned plain records and result wrappers. An immutable capture may include an enum or eligible record containing one. Distinct enum declarations remain distinct types, and all matches remain exhaustive. The local extension does not make enum-bearing callbacks a C/foreign/retained native binding ABI; such signatures or captures are refused in native binding builds. Other existing callable limitations remain.

For ordinary graph compiler invocations without native bindings, the package front end can reuse successful import parses for identical exact source text within that invocation. At most 128 distinct texts and 1,048,576 characters are retained. Each existing verification pass still re-reads, hashes and checks package pins; failed parses and diagnostic paths are not cached. No persistent or cross-invocation verified state is reused, and native-manifest/prepared-receipt paths remain unchanged. This does not promise quicker full native builds or authorize concurrent package edits.
