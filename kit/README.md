# Portal · 1.22.0-rc.108

Portal source release candidate for Linux GNU, with native programs, reusable packages, a local offline installer and source inspection tools. Original project source is licensed under Apache-2.0. [Unicode data notices](compiler/bundle/docs/NOTICES.md) accompany separately licensed tables. The documented support matrix records tested environments; this source candidate is unsigned.

Use a trusted copy with a separately verified digest. Start in this extracted directory with Bash, CPython 3.12.14, GCC 14.2, GNU Make and coreutils on the [recorded Linux profile](compiler/bundle/docs/SUPPORT.md). Use an executable temporary directory outside the source tree.

    set -e
    HOME_DIR=$(mktemp -d)/portal
    python3 -B install.py "$HOME_DIR" --doctor
    python3 -B install.py "$HOME_DIR" --verify
    P="$HOME_DIR/current/bin/portal"
    "$P" --version --json
    "$P" support --cc gcc

For an installed Clang or other explicitly selected trusted C driver, use the same health gate with --cc DRIVER, for example: python3 -B install.py "$HOME_DIR" --doctor --cc clang. This does not change the SDK slot identity or subsequent compiler defaults.

The managed installer chooses a locally precompiled compiler image when compatible. Use `--source-only` for a smaller installation, or `--precompile` to require the image. See [compiler startup](compiler/bundle/docs/FRONTEND.md) for the measured tradeoff and profile behavior.

Next follow the [three examples](compiler/bundle/docs/PORTAL-GETTING-STARTED.md) in the same shell. For a persistent installation choose a new dedicated path under an existing directory. No system changes or registry access are needed.

* [Selective impact and entry cases](compiler/bundle/docs/IMPACT.md)
* [Reusable source packages](compiler/bundle/docs/PACKAGE.md)
* [Optional HTTP(S) client and host dependency](compiler/bundle/docs/HTTP.md)
* [Project packaging and a C handoff](compiler/bundle/docs/WORKFLOWS.md)
* [Notice packet preparation and verification](compiler/bundle/docs/NOTICES.md)
* [Version selection, rollback and reproducible packaging](RELEASE.md)
