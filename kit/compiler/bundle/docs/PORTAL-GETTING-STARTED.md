# Portal source kit · 1.22.0-rc.5

Use a trusted source copy on the [supported host](SUPPORT.md). The examples use checked integers, typed JSON, local packages and Unicode. From the extracted kit use the outer README to install first. In an installed copy, set P to the absolute current/bin/portal path, then use Bash.

    set -e
    SDK=$(dirname "$(dirname "$(readlink -f "$P")")")
    W=$(mktemp -d)
    cp -R "$SDK/examples" "$W/work"
    cd "$W/work"
    "$P" compiler build gap.portal -o gap
    ./gap 91 107

Expect 16. The two arguments are nonnegative decimal readings. Invalid readings exit 1.

## Track maintenance from JSON

    cd "$W/work/meter"
    "$P" add ../interval --alias rules
    "$P" package-check
    "$P" api --from main.portal schedule::remaining --format text
    "$P" check --diagnostics json
    "$P" test --cases cases.json --keep-build
    .portal/bin/meter '{"unit":"pump","cycles":47,"interval":50}'

Expect five passing tests and `{"unit":"pump","remaining":3}`. The local package has a version, the lock records alias rules, and the caller uses schedule. Commit portal.lock.json and the entire .portal-vendor directory. Change the package version before updating with `"$P" update rules ../interval`. A check does not execute tests. Inspect [diagnostic spans](PROJECT-CHECK.md) against the checked revision.

## Shorten Unicode display names

    cd "$W/work/labels"
    "$P" add-stdlib unicode@15.1.0
    "$P" add-stdlib graphemes@15.1.0
    "$P" test --cases cases.json --keep-build
    .portal/bin/labels '🎨👩‍🔧a!'

Expect six passing tests and 🎨👩‍🔧a. The input is normalized to NFC and then shortened to three extended grapheme clusters. Use the [notice workflow](NOTICES.md) before transferring a binary or source artifact.

## Control flow

Use `else if` for ordered, mutually exclusive alternatives. Each condition is evaluated only if all previous alternatives were false. An optional final `else` handles the remaining cases.

    fn magnitude_class(value:i64)->i64{
     if value<0{return -1;}
     else if value==0{return 0;}
     else{return 1;}
    }

Use `continue;` within a `while` to skip the remaining statements and re-evaluate the loop condition. It targets the innermost loop, like `break;` targets the innermost loop's exit. Both release any arenas exited by the jump, leaving enclosing regions intact. Increment a manual loop counter before a continue that would otherwise skip its update. `continue` is a reserved keyword in this revision; rename any older identifier that uses that spelling.

## Next steps

[Export a library](PACKAGE.md) · [Source transport and C handoff](WORKFLOWS.md) · [Build options](BUILD.md) · [Toolchain limits](SUPPORT.md)

Run `"$P" stdlib-versions` for the local catalog and `"$P" api --stdlib text --format text` for package signatures. See the short references for [text](TEXT.md), [Unicode](UNICODE.md), [numbers](NUMBERS.md), [math](MATH.md), [grouping](GROUPS.md), [sorting integers, floating point readings and text](ORDERING.md), [fields](FIELDS.md), [independent regular files](INPUTS.md), [shared task context](TASK-CONTEXT.md) and [child processes](COMMUNICATE.md).

## Start a new project

    cd "$W/work"
    "$P" --edition graph-v1 new shipping
    cd shipping
    "$P" test
    "$P" run

Expect 42. The project file is `portal.json`, with `src/main.portal` and `tests/calc.portal`. Name local package descriptors `portal-package.json`. Commit the lock and vendored sources together. Keep the generated `.portal/` directory out of version control.

Older project descriptors select their original lock, vendor and build paths automatically. Both source suffixes are accepted. Keep the existing filenames and import paths together. Do not mix old and new project layouts in one directory. Use a new checkout when migrating. Rebuild binary plugins with this SDK.
