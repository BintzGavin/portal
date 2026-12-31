# Repeated full builds

Choose this opt-in path when you need the ordinary graph-v1 executable on a series of requests, for example from an editor. It uses the same compiler, optimization setting, project package checks and atomic publication. The existing incremental session is available for module-by-module compilation during frequent edits. Ordinary build, check, test and run commands are unchanged.

From a trusted workspace with a graph-v1 meter project from the walkthrough after pinning rules, set P to the absolute path of the kit's current/bin/portal. Keep the SDK and the workspace disjoint.

```sh
"$P" build-session --workspace "$PWD" --graph-full --preview --cc gcc <<'REQUESTS'
{"id":1,"project":"meter","opt":"O2"}
{"id":2,"project":"meter","opt":"O2"}
{"quit":true}
REQUESTS
```

For an editor keep the process open, submit one JSON line, wait for one reply, then make edits or send another request. Only consume the executable after status ok. With `--preview`, the result is in .portal/preview. Without it, a successful session can replace a tested application in .portal/bin. See [build choices](WORKFLOWS.md). A failed build can leave a previous executable intact. cache.executable_reused indicates an exact in-place hit. Success stdout retains the ordinary build message. An unknown request or unsupported profile returns invalid_request. Tests and application runs remain separate.

## Validation and tradeoffs

Each request hashes project .portal sources, manifest, lock and all vendored files. A hit checks the output bytes and actual permission mode, resolved compiler, observed tool and library identities, include search paths, directory topology, and content of all resolved headers. A changed source or unknown output runs a full build. The compiler emits a dependency file and the linker traces input files on that build. Changed builds can retain the prior search and tool observations only when the new trace, profile, headers and identities agree. Failed or incomplete observations cannot create a cache entry. Successful builds with diagnostics are not retained.

The SDK is verified at startup. The implementation fingerprints captured tools and link inputs by SHA-256 and relies on reliable local file identities to avoid rereading unchanged tools. It compares device, inode, mode, size, nanosecond mtime and ctime. Missing search paths are guarded. Use stable, ordinary installed tools and local system headers. No cached program image, object, AST, network service or new dependency installation is required. Up to 16 project/profile results and 8192 KiB of accounted payload are retained by default. Set --cache-entries or --cache-kib to tune the existing bounded LRU. Decoded state for the most recent dependency set and kernel watches are additional memory.

* Without --events, all observed paths are checked individually. This is the default full-session policy.
* With --events, Linux inotify accelerates SDK and ancillary file validation. The guard separately rechecks concrete dependencies, directories and missing paths. At most two sets of 4096 paths are watched. Any event including queue overflow, failed registration or uncertain state returns to direct path checks. An SDK change requires restart. Only use this mode where local write notifications are reliable.
* With --revalidate instead of --events, rerun the ordinary compiler and linker on every request. For a fresh CLI use portal build. For the previous edition switch back to the unmodified Kit 1 installation and restart the session.

## Limits

Only trusted single-writer local x86-64 GNU/Linux graph-v1 projects with a fixed environment and SDK are covered. The session rejects project symlinks. No prepared native receipts, custom C bindings, object store, parallel job setting or shared writers in this mode. Avoid concurrent writes, memory-mapped writes to installed files, dynamic compiler wrappers, mutable tool configurations, opaque plugins, nondeterministic macros, network filesystems and changes outside discovered inputs. Restart after SDK switches, driver configuration or environment changes. Use clean full builds and the entire suite for qualification. This validation does not authenticate the compiler or guarantee stability between checking and using a result.
