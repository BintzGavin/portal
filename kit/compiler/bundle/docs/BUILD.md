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
