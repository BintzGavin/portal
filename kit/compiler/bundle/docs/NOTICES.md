# Prepare Unicode notices for an artifact

Original Portal source is Apache-2.0. Unicode data retains its own license and notices. This tool creates a notice packet for a chosen artifact; it does not automatically inspect external linked libraries or authenticate a binary.

From the [labels walkthrough](PORTAL-GETTING-STARTED.md), in the same shell, use a fresh destination per subject.

    cd "$W/work/labels"
    "$SDK/bin/portal-notices" --unicode .portal/bin/labels --out "$W/labels-notices"
    "$SDK/bin/portal-notices" --unicode .portal/bin/labels --verify "$W/labels-notices"
    (cd "$W/labels-notices" && sha256sum --strict -c SHA256SUMS)

Repeat with the exact C archive or recipient executable when relevant. Keep the whole directory with the identified subject. The packet records the subject SHA-256 and the installed source identity. Verification requires the same source identity and filenames, the same subject bytes and exact notice contents. Use trusted local inputs with a single writer. The operator selects Unicode use explicitly. There is no automatic dependency detection.

The kit contains modified and compacted tables derived from Unicode 15.1.0 data, © 2023 Unicode, Inc. The pinned input and output hashes are in [the provenance record](UNICODE-PROVENANCE.json). The supplied [Unicode License V3](../lib/ucd/UNICODE-LICENSE.txt) and [Debian notice](../lib/ucd/copyright) are preserved byte for byte. Debian's historical attribution mentions older data. The Unicode License V3 grants redistribution with the copyright and permission notice; retain the supplied historical attribution as well. Keep applicable copyright, permission and modification notices with copies and accompanying documentation. A C comment can disappear during compilation.

Before transferring an application, inspect both the generated units and the exported include directory. Exports can contain complete runtime headers even for features the application never calls. Review the full archive, including test units, package inputs and build scripts. Check the final executable and its link dependencies independently. The Unicode tool covers only the notices explicitly selected by the operator.

The SDK depends on separate host tools. Generated applications can depend on libc and optional libraries such as libm, SQLite, zlib or external C packages. Review each linked and copied component, including static-link obligations, as part of a particular deployment. The Unicode packet does not cover these components. Project-owned runtime source is Apache-2.0; any separately incorporated code and linked libraries retain their own terms.
