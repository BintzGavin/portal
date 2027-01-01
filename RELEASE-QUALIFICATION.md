# Release qualification and history

## Release qualification

<!-- BEGIN CURRENT RELEASE PROOF -->
**Current recorded release: 1.22.0-rc.34.** [Install qualification](qa/release-qualification-rc34.json) passed 12 native application/control groups across 4 combinations of CPython 3.12.16, CLANG 19.1.7, GCC 14.2.0, and source/locally precompiled frontends on Linux x86-64 (glibc). Every recorded support probe and post-use inventory check passed. Source bundle manifest SHA-256: `b1fdeed5d2ab0ea7329f60f894d828b6e23d25a803b724c4fde34162ee0030d7`. This is recorded local evidence, not a general production or additional-platform guarantee.
<!-- END CURRENT RELEASE PROOF -->

RC34 is a focused optional SHA-256 source qualification. The last full 296-group integrated matrix is [RC33](qa/release-qualification-rc33.json). RC34 adds no new full matrix or platform/registry guarantee.

After recording the current release matrix, refresh this proof with `python3 -B qa/readme-proof.py` and verify it with `python3 -B qa/readme-proof.py --check` before assembling the public source release. Historical results below remain unchanged.

The [release test matrix](qa/release-qualification.py) installs both source and locally precompiled frontends into temporary directories, tests the actual resulting executables with each supplied C driver, and verifies the installed inventory again. Run with installed toolchains, for example:

```sh
python3 -B qa/release-qualification.py \
  --python /usr/bin/python3.13 --cc /usr/bin/gcc \
  --out /tmp/portal-qualification.json
```

Add repeatable `--python` and `--cc` flags for an available toolchain. The installer doctor and revision-bound entry fixture suite use the default GCC; application tests and the explicit doctor use each selected driver.

[Recorded RC16 results](qa/release-qualification-rc16.json) cover 136 groups across eight supported source/precompiled frontend and toolchain configurations on Linux x86-64 GNU. The new matrix includes an actual read-only SQLite inventory query using the available host SQLite 3.46.1 runtime. [SQLite mode tests](qa/sqlite-open-mode-results.json) cover 120 independent native ledger query results plus explicit access, prepared write refusal, legacy fallback and unchanged database file controls across both C drivers and all three compiler modes. Managed RC15→16 install, upgrade, rollback and reselection passed. Source bundle SHA-256: `38db6f9177762dc22d65d326a2150950c0e6e20de0653e5e72dd8a18f56c872f`.

[Recorded RC15 results](qa/release-qualification-rc15.json) cover 128 check groups across the same eight toolchain and frontend combinations. **All eight** now pass the published local support probe, including CPython 3.12.16; no new OS or architecture is claimed. The native process supervisor also passed [424 outcome controls and four 128 KiB binary echo checks](qa/process-supervision-results.json) across GCC and Clang, with both pidfd readiness and the forced fallback path. The fallback covers system calls that return an error; sandbox policies that terminate the process are outside this support scope. The installed source kit upgraded from RC14, passed its native application, rolled back and reselected RC15. Verified bundle SHA-256: `c5596098b6163dd4074374c75572a6b06fd27396586139150a68b4accacce604`.

[Recorded RC14 results](qa/release-qualification-rc14.json) cover all eight combinations of CPython 3.13.5 and 3.12.16, GCC 14.2.0 and Clang 19.1.7, and source and locally precompiled frontends. All 120 application/control groups passed on Linux x86-64 GNU (15 per cohort), now including locked FIFO reachability and projected search over real sensor queries. The four 3.13.5 combinations passed the recorded support probe; 3.12.16 remains outside that published matrix. Exact bundle manifest SHA-256: `998d26e65882ef626b0ef7d4e1e2be1ba3750e733101b2de0ab90960017c546a`. No new platform support is claimed.

[Recorded RC12 results](qa/release-qualification-results.json) cover eight combinations of CPython 3.13.5 and 3.12.16, GCC 14.2.0 and Clang 19.1.7, and source and precompiled frontends. All 104 check groups passed on one Linux x86-64 GNU host. Four combinations on 3.13.5 also passed the existing support probe; 3.12.16 remains outside the recorded support matrix despite passing these local application checks. Tests cover packages, Unicode, routing, binary file parsing, sorted data, checked arithmetic, native integer maps, CRC, durable FIFO and revision-bound entry cases. These results do not establish other operating systems, architectures, optional native libraries or a general production guarantee.

See the [developer guide](kit/compiler/bundle/docs/PORTAL-GETTING-STARTED.md) and [release operations](kit/RELEASE.md). [Janus](https://github.com/BintzGavin/janus), the application execution layer, is independent of Portal.
