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
