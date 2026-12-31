# Verify and transfer a project

Continue the [walkthrough](PORTAL-GETTING-STARTED.md) in the same Bash shell. The following examples use the labels project. Rebuild notices whenever the subject changes. Work offline with one trusted writer and fresh destinations outside the SDK and project.

## Send Portal source to another matching installation

    cd "$W/work/labels"
    "$P" pack --include cases.json --list
    "$P" pack --include cases.json --out "$W/labels.tar.gz"
    mkdir "$W/receive"
    tar xzf "$W/labels.tar.gz" -C "$W/receive"
    cd "$W/receive/labels"
    sha256sum --strict -c SHA256SUMS
    "$P" --version --json
    cat PORTAL.json
    cd project
    "$P" package-check
    "$P" test --cases cases.json --keep-build

For a real transfer, authenticate the archive digest separately before extracting. Compare the kit, SDK source digest and interfaces with PORTAL.json. Stop on a mismatch. Pack reads entry and test sources and includes all locked vendors, plus explicit data files. Review the list for sensitive inputs. It does not infer arbitrary runtime files or include the compiler. Prepared native projects are excluded. See [limits](SUPPORT.md).

## Hand off C source to a recipient with GNU Make

    cd "$W/work/labels"
    "$P" dist --with-tests --out "$W/labels-c.tar.gz"
    mkdir "$W/c-recipient"
    tar xzf "$W/labels-c.tar.gz" -C "$W/c-recipient"
    cd "$W/c-recipient/labels"
    make CC=gcc all check
    bin/app '🎨👩‍🔧a!'

Use a fresh directory per toolchain. The C recipient uses GNU Make, Bash or a compatible shell, GNU coreutils, the C toolchain, libc development files and any required host libraries. Make runs the exported manifest tests. Entry cases from cases.json must be checked separately. Generated source includes runtime material. Follow [the notice procedure](NOTICES.md) for this executable and its C archive. Do not assume permission to redistribute either.

For a preview use `"$P" build --preview` from a Portal project. Inspect .portal/preview/NAME after success. For a tested executable use [retained builds](KEEP.md). Ordinary build and run may replace the regular executable.
