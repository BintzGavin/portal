# Build choices for trusted local projects

Use the [meter project](PORTAL-GETTING-STARTED.md) after pinning rules. From its directory run `portal build` for a full build, or `portal build --incremental` for per-module objects under .portal/graph-incremental. Both normally write .portal/bin/meter. A failed command can leave a previous executable in place.

Full builds are the baseline. Use [cross-process receipt reuse](CACHED-BUILD.md) for repeated unchanged trusted graph-v1 builds, or the resident session for lower latency. Try incremental builds for repeated edits. An unsupported incremental configuration should be rebuilt in full. Optional --compact and --static-pie require separate host tooling and deployment review. This source variant makes no additional qualification claims for these options.

[Preview an edit](WORKFLOWS.md), [retain an executable only after tests](KEEP.md), [diagnose a project](PROJECT-CHECK.md), [run repeated full builds](FULL-SESSION.md) or [run a retained test session](TEST-SESSION.md). The CLI examples assume the selected installation's bin directory is on PATH.

## Fixed-width integer builds

Ordinary and graph-v1 builds support the seven [fixed-width integer types](NUMBERS.md#fixed-width-integers) in both full and incremental partitions. A width helper snapshot is embedded in the shared program header; its exact contents participate in native object and resident dependency cache keys. A changed helper invalidates every module in that program, whereas body-only edits still reuse unaffected modules. A record layout change invalidates the common ABI. A program with no width helper use keeps its existing native object keys. Verified SDKs and persistent sessions still reject installation drift. Direct trusted compiler builds without a session use the current header bytes. Previously successful outputs remain intact when a build fails. This change does not qualify prepared native width signatures, optional compact/static modes or C distribution for these types.

## Experimental reachable prototype partition headers

For trusted local **ordinary compiler** incremental builds or graph-v1 project incremental builds, explicitly opt in:

    PORTAL_INCREMENTAL_PROTOTYPES=reachable portal compiler build main.portal --incremental-dir .portal/objects -o app
    PORTAL_INCREMENTAL_PROTOTYPES=reachable portal build --incremental --jobs 2

The compiler checks the whole program before native reuse. An exact emitter-owned function-prototype inventory lets a translation unit retain only declarations it may reference. The raw conservative identifier scan includes comments and string literals, shared type/runtime/helper code and resolved dependency bytes; a bounded actual compiler preprocessing probe also retains active macro-expanded names. Unknown generated directives, token-pasting or context-sensitive macro forms, include/driver overrides, unusual inventory/dependency forms and prepared native configurations fall back to the complete header. Every non-prototype byte and line count remains intact. Dependency scanning still uses the complete program header. Each actual pruned C translation unit compiles with its own header, and this experimental mode uses a distinct object-cache identity. Common nominal layouts and helper changes still invalidate every affected unit.

This is optional because pruning can be slower on cold builds, exact hits and body-only edits. In two actual fresh alternating development rounds over two separate four-to-six-module applications, ordinary and graph-v1 GCC14.2/Clang19.1.7 builds retained exact native executable bytes. The observed paired median wall-time ratio was 0.59 for local-signature edits (88 to 16 compiled objects in total) and 0.70 for exported-signature edits (52 to 16). Cold, warm and body-only ratios were 1.17, 1.30 and 1.29; common layout changes still recompiled every partition. These are scoped local measurements, not a compiler-wide performance claim. Source paths and native compiler options remain trusted/stable as in the ordinary incremental cache. The ordinary default remains unchanged. Experimental qualification does not extend to hosted, shared object-store, persistent-session, prepared-native optimization or C export paths.

## Experimental fresh native precompiled header

For trusted local serial incremental native builds, explicitly opt in:

    PORTAL_INCREMENTAL_HEADER=pch portal compiler build main.portal --incremental-dir .portal/objects -o app
    PORTAL_INCREMENTAL_HEADER=pch portal build --incremental --jobs 1

A cold build or common ABI edit can require many native C translation units to parse the same generated type, helper and runtime headers. This profile asks the existing qualified Linux GNU GCC or Clang driver to prepare that common header once in the current build's temporary directory. GCC must confirm that the precompiled header was actually loaded; Clang receives the explicit native precompiled-header argument. The generated function body and source line numbering are retained. Compiler-native precompiled headers are never distributed or stored in the incremental cache.

The ordinary complete dependency scan and object inputs are retained. The profile uses distinctly keyed native objects. Header dependencies are checked for changed bytes before and after precompiled-header preparation; an observed change fails closed before publishing objects. Exact cache hits and fewer than four missing objects do not prepare a header. Unknown, script or overridden toolchains, context-sensitive generated or dependency macros, oversize artifacts, unqualified drivers, prepared native, existing reachable-prototype mode, shared/resident builds and parallel jobs fall back to ordinary compilation. If native artifact preparation fails or a compiler does not accept its use, the original native source and flags are used. The artifact is limited to 32 MiB, exists only during that build, and is removed by the existing temporary-directory lifecycle.

On 16 independent paired local application cohorts, the median elapsed-time ratios versus ordinary incremental compilation were 0.723 for cold builds and 0.749 for common-layout rebuilds; exact warm, body-only edit and restored-cache ratios were 1.078, 1.017 and 1.007. All measured output and native artifact comparisons matched. These measurements are scoped to the qualified Linux x86-64 drivers and workloads; there is no universal build or runtime speed claim. Defaults remain unchanged. The profile is not combined with reachable-prototype pruning or parallel native jobs.
