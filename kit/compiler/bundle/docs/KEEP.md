# Keep the tested application

In an explicit graph-v1 project, run `portal test --cases cases.json --keep-build`. The compiler builds each declared test and stages the entry under `.portal/bin`. It runs every entry case against that executable. Only a complete pass and unchanged checked inputs allow it to rename that same executable over `.portal/bin/NAME`. Check the exit status and the printed SHA-256. Do not follow it with a separate build. Ordinary test and build commands still work independently.

| Need | Choice |
|---|---|
| Broadest graph support, including streaming stdin or O1 | Use the command above. |
| Amortize compiler startup across test roots on supported Linux | Use `portal fast test --cases cases.json --keep-build`. No image required. |
| Repeated work on a compatible graph | Add `--incremental` to either command for module objects. Unsupported features fail explicitly. Remove the flag to use full compilation. |
| Prepared static native library | Supply the existing `--native-receipt prep/receipt.json`. Raw manifests are excluded. |
| Quick edit previews only | Use [a separate preview](WORKFLOWS.md) with `--preview` on a graph build or graph session. Ordinary builds still overwrite the normal output. |

Use trusted, stable local inputs with a single writer and no project symlinks. Before reading the manifest and again after success, the command checks project .portal sources, vendor inventory, project manifest and lock, case file, any explicitly declared fixture files, C driver and any explicit prepared receipt with recorded inputs. A change anywhere in that set can block retention, including an unused .portal file. It also checks the previous output and the staged executable. A missing target is allowed. The compiler can still create directories or populate the incremental object cache on failure.

This is a local build convenience. It does not isolate test code, revert side effects, sign binaries, freeze the SDK, system toolchain, undeclared runtime data or arbitrary external state, or lock files against concurrent changes. Keep them stable. A change followed by restoration between checks can escape detection. Use repeatable `--fixture DATA` for project-relative regular file inputs. It snapshots those bytes for each entry case in a fresh temporary directory and refuses retention if declared fixture bytes changed. This does not isolate module tests or absolute-path/external effects. The executable runs at a temporary path before rename. Do not rely on that path or the presence of other test files. Atomic replacement covers the directory entry only. Power loss, interruption or output stream failure near rename can leave a completed replacement even if the caller saw no confirmation. Inspect the output before retrying. Test the shipped environment separately.

## Fixed-width integer entry cases

A two-module graph-v1 application using [fixed-width integer types](NUMBERS.md#fixed-width-integers) has passed full and incremental builds, with matching application output, and one-shot and resident incremental retained entry cases. Incremental retention uses the same exact shared-header fingerprints and publication checks as other incremental builds. An older kept binary is not the newly requested build. Prepared width bindings remain outside this qualification.
