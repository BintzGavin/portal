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

## Fixed-width local C handoff

For trusted direct monolithic native builds, Portal matches `i8`, `i16`, `i32`, `u8`, `u16`, `u32`, and `u64` to the exact C types from `<stdint.h>`. Example Portal declaration (a C function writes its output through the final pointer and returns zero on success):

    extern "local" fn advance(n:u64, step:u8)->result<u64>;
    fn main()->i64{
        let r:result<u64>=advance(18446744073709551614u64,1u8);
        if !is_ok(r){return 1;}
        print(u64_text(value(r)));return 0;
    }

The trusted C header and implementation must agree exactly:

    #include <stdint.h>
    int advance(uint64_t n, uint8_t step, uint64_t *out);

    int advance(uint64_t n, uint8_t step, uint64_t *out) {
        if (UINT64_MAX-n < step) return 1;
        *out = n + step;
        return 0;
    }

Compile the C implementation and use `portal compiler build main.portal --local-header advance.h --local-object advance.o -o app` (use absolute paths when needed). Matching exact native scalar signatures and plain record fields are checked at C compile time, including record size, alignment, offsets, and exact field types. A signed/unsigned mismatch cannot be accepted merely because the two types occupy the same number of bytes. Native record fields use C alignment; this is not a packed wire format or a stable binary ABI across versions. Keep the C source, header and object together and rebuild against the matching kit. The trusted C implementation owns its overflow and side-effect behavior.

This is the checked direct local bridge, not an expansion of native bindgen, prepared manifests, retained compiler paths, generated callbacks, arbitrary pointer access, or cross-target support. Those paths need separate qualification. See [fixed-width integers](NUMBERS.md#fixed-width-integers).

Native [f32](FLOAT32.md) maps to exact C `float` in the trusted direct bridge, including plain scalar and record results. Nonfinite returned float values are rejected before they enter Portal. Keep the qualified default floating-point rounding environment and startup C locale unchanged in trusted native code; prepared native signatures and callback paths are not widened by this direct ABI capability.


## Optional prepared shared libraries

Static native preparation remains the default. A trusted project's existing format-1 native preparation spec can explicitly set top-level `"linkage": "shared"` and declare one or more exact installed pkg-config package versions per binding. This opts into prepared shared libraries, not arbitrary dynamic loading or a new native ABI.

    portal native prepare --project "$PWD" --spec native-spec.json --out prepared
    portal native verify --project "$PWD" --receipt prepared/receipt.json
    portal compiler --edition graph-v1 build main.portal --source-root "$PWD" \
      --cc /usr/bin/gcc --native-receipt prepared/receipt.json -o app

The qualified route is installed GCC on Linux x86-64 GNU, monolithic graph-v1 check/build only. Prepared shared builds reject Clang, incremental, retained/test-keep, policy and source distribution routes. Unchanged static preparation and ordinary direct native paths retain their respective support. Installed GNU readelf and ldconfig inspect and resolve canonical ELF shared objects, exact SONAMEs and the complete dependency closure; native preparation never installs or downloads libraries. Version pins and exact system file hashes are checked before and after linking. Compiler-selected runtime libraries and implicit libc are included in the checked build-time dependency closure. Unused libraries may be omitted by GNU as-needed, but output DT_NEEDED entries outside the verified closure are rejected. Loader/compiler override environments are rejected.

The resulting executable uses the ordinary system loader at execution time. Build-time receipt checks provide no runtime integrity guarantee, isolation, or sandbox. Use trusted code and stable installed libraries. No new record/callback/foreign ABI is claimed. Real libcurl, OpenSSL SSL/crypto, mixed SQLite, static zlib and a loopback opaque-resource HTTPS control exercise this scope. General Clang qualification tests the explicit shared-route refusal, not Clang shared-library linkage.

## Optional curated SHA-256 adapter

For a standalone ordinary or typed-callable monolithic native program on the
recorded GNU/Linux host, explicitly declare the audited host adapter:

    extern "crypto" fn sha256(data:str)->result<str>;
    fn main()->i64{
      let digest:result<str>=sha256("abc");
      if !is_ok(digest){eprint(error(digest));return 2;}
      print(hex_encode(value(digest)));return 0;
    }

The return is exactly 32 raw SHA-256 digest bytes, not hex text. It accepts
arbitrary bytes, including empty input and NUL, up to 64 MiB inclusive.
Larger input returns `sha256 input limit`. A cryptographic provider failure
returns `sha256 digest failed`; no partial digest is returned. The existing
region ownership and allocation-failure rules apply. Use the existing bounded
file read for a small trusted file. This one-shot adapter does not stream,
authenticate data, encrypt, or hash secrets for password storage. Comparing
checksums is only useful when the expected checksum is trusted independently.

It invokes host OpenSSL EVP and requires installed OpenSSL development headers
and libcrypto. Only programs with the explicit native declaration add
`-lcrypto`; unrelated programs retain their existing links. Curated foreign
calls are classified `curated_native`, are unavailable in named workers and
live policy modules, and do not support ordinary incremental builds. The
existing graph-v1 direct-curated-native guard remains: graph projects must use
an explicitly prepared local C bridge through the existing native preparation
mechanism, not this declaration. A graph bridge that wraps EVP is possible
already, using a version-pinned libcrypto pkg-config specification and the
documented 64 KiB bounded output ABI; the prepared shared path stays GNU
GCC-only. This does not make Portal a portable static cryptographic provider
or change the graph preparation trust boundary.

## Parse command-line arguments

Pin the optional source-only package with
`portal add-stdlib cli@0.1.0 --alias cli`. It handles explicit long options
and positionals, without shell evaluation or implicit type conversion.

    use "pkg:cli" as cli;
    fn main()->i64{
      let rules:vec<cli::Rule>=vec_new<cli::Rule>();
      push(rules,cli::Rule("output",true,false));
      push(rules,cli::Rule("verbose",false,false));
      push(rules,cli::Rule("tag",true,true));
      let parsed:result<vec<cli::Item>>=cli::parse_cli(rules);
      if !is_ok(parsed){eprint(error(parsed));return 2;}
      let items:vec<cli::Item>=value(parsed);
      let output:result<str>=cli::option(items,"output");
      if !is_ok(output){eprint("output required");return 2;}
      print(value(output));print("\n");
      return 0;
    }

A rule contains `name`, `takes_value` and `repeatable`. The name excludes
the leading dashes: 1–64 ASCII bytes, beginning with a lowercase letter and
thereafter lowercase letters, digits or hyphen. At most 64 unique rules.
The parser accepts up to 128 argument tokens of at most 4096 bytes each
(excluding the executable name). Use `--output path` or `--output=path`.
A value in the next token may start with one dash (including negative
numbers) but cannot start with two; use `--output=--literal` for that value.
An empty value, including `--output=`, is valid. Bare `--` ends option
interpretation and is not emitted; all later tokens are positionals.
A single dash or single-dash-prefixed token is a positional, not a short
option. Unknown options, flags with an equals sign and duplicate
nonrepeatable options are errors. There is no guessing, automatic help,
required/default value policy, short-option bundling or type conversion.

`parse_cli(rules)` reads the current process arguments excluding argv[0].
`parse(args:vec<str>,rules:vec<Rule>)` accepts explicitly supplied byte
strings, including embedded NUL where the process argv itself cannot.
Both return `result<vec<Item>>`, in original occurrence order.
Each item has `name`, `value`, and `kind`: 0 is a positional with empty
name, 1 a flag with empty value, 2 an option with a supplied value.
Inputs and schemas remain unchanged, and the output owns its data even
across inner arena exit. No partial output is returned on a failed parse.
Schema validation precedes argument count and token length checks, which
precede token interpretation. For an option occurrence unknown name is
checked first, then repetition, then flag/value spelling. Errors:
`cli schema limit`, `cli schema name`, `cli schema duplicate`,
`cli argument limit`, `cli token limit`, `cli unknown option`,
`cli duplicate option`, `cli flag value`, and `cli missing value`.

Use `positionals(items)` and `values(items,name)` for fresh ordered
vectors of positional or named value occurrences. `has(items,name)`
checks for an option or flag occurrence. `option(items,name)` returns
its single value or `cli absent value` / `cli multiple values`; flags
are not values. These helpers consume no process input. The package
does not execute commands, inspect the filesystem, read environment
variables, expand globs or grant authorization. Implement application
validation (including required options, numeric parsing, ranges and
mutually exclusive choices) separately.

## Call an HTTP API from a native program

The optional [HTTP(S) client](HTTP.md) is a pinned local source package over
a curated host libcurl adapter. Ordinary and typed monolithic builds link
libcurl only when an explicit adapter declaration is imported. Other builds,
including the earlier loopback-only HTTP API, retain their existing profiles.
