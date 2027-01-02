# Source release operations

Start with [installation](README.md). Keep your previous verified source archive and installed slot ID for rollback. These profiles have separate managed IDs and source hashes. Stop active sessions before switching versions. Do not merge installation trees.

From the extracted minimal kit, set HOME_DIR to a trusted existing managed home and record the current ID from --list. To upgrade, then revert to that ID, run the following, supplying OLD_ID before rollback.

    python3 -B install.py "$HOME_DIR" --list
    python3 -B install.py "$HOME_DIR" --upgrade --doctor
    python3 -B install.py "$HOME_DIR" --verify
    python3 -B install.py "$HOME_DIR" --rollback "$OLD_ID"
    python3 -B install.py "$HOME_DIR" --verify

When using an explicit trusted C driver, pass --doctor --cc DRIVER during installation, upgrade or selection. The requested native health check must succeed before the active SDK changes. Omit --cc for the existing GCC default; this option does not store a driver choice in the slot.

The managed installer chooses a compatible local frontend image by default. For install or upgrade, pass `--source-only` to keep the source profile or `--precompile` to require the image. These flags cannot be used with listing, verification, rollback, selection or removal. Source and image installations have different managed IDs, even for the same source bundle. See [compiler startup](compiler/bundle/docs/FRONTEND.md).

Use --use with the minimal slot ID to switch back. For reversible removal, choose a fresh location on the same filesystem outside both directories. This moves the whole installation without deleting its contents.

    python3 -B install.py "$HOME_DIR" --uninstall-to "$HOME_DIR.saved"
    python3 -B install.py "$HOME_DIR.saved" --verify

Build the unsigned source archive, SPDX inventory, per-file review, dependencies and checksums in a fresh destination. Verify against an independently trusted extraction.

    OUT=$(mktemp -d)/release
    python3 -B release.py "$OUT"
    python3 -B release.py --verify "$OUT"
    (cd "$OUT" && sha256sum --strict -c SHA256SUMS)

The release inventory uses a fixed metadata epoch for reproducibility. Its SPDX document data license is separate from software rights. SHA-1 fields are present for SPDX verification. Use SHA-256 to compare artifacts. A checksummed archive is not an authenticated release.

Project source is Apache-2.0. The Unicode derivative tables retain their own notices; review target-specific libraries and any copied or statically linked dependencies when distributing a generated program. The archive is unsigned.

## Package identity gate

This versioned source archive is installed directly. It has no public registry identity. The bare Portal name on PyPI refers to an unrelated project. Keep the portal command and project filenames. Before any distribution through a registry, confirm publisher authority, choose a publisher-qualified identifier with an explicit version and verify its ownership and source digest. No registry publication or signed release is implied.
