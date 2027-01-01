"""Exercise installed Portal across explicit Python/C-driver pairs.

No downloads, system installation or source mutations. Reports the existing support
matrix separately from application outcomes; an unlisted host remains unlisted.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import zlib

ROOT = Path(__file__).resolve().parents[1]


def qualify(python, drivers, report):
    with tempfile.TemporaryDirectory(prefix="portal-release-") as work:
        root = Path(work)
        shims = root / "bin"
        shims.mkdir()
        (shims / "python3").symlink_to(python)
        env = dict(os.environ, PATH=str(shims) + os.pathsep + os.environ["PATH"],
                   PYTHONDONTWRITEBYTECODE="1")

        def run(args, *, cwd=root, expected=0):
            result = subprocess.run(list(map(str, args)), cwd=cwd, env=env,
                                    capture_output=True, timeout=600)
            if result.returncode != expected:
                raise RuntimeError(f"{args}: {result.returncode}\n"
                                   + result.stdout.decode(errors="replace")
                                   + result.stderr.decode(errors="replace"))
            return result.stdout

        version = run([python, "-c", "import platform;print(platform.python_version())"]).decode().strip()
        for profile in ("source", "image"):
            home = root / profile
            flags = ["--precompile"] if profile == "image" else []
            run([python, "-B", ROOT / "kit/install.py", home, "--doctor", *flags])
            run([python, "-B", ROOT / "kit/install.py", home, "--verify"])
            portal = home / "current/bin/portal"
            identity = json.loads(run([portal, "--version", "--json"]))
            assert identity["image_present"] == (profile == "image")
            for i, cc in enumerate(drivers):
                start = time.monotonic()
                row = dict(python=version, frontend=profile, identity=identity, checks={})
                report.append(row)
                # Record the official status without promoting an unlisted host.
                result = subprocess.run([portal, "support", "--cc", cc],
                                        cwd=root, env=env, capture_output=True, timeout=180)
                support = json.loads(result.stdout)
                assert support["inventory"] == "pass"
                assert (result.returncode == 0) == support["ok"]
                if not support["ok"]:
                    assert support["matrix"] == "fail", support
                row["support"] = support
                probe = json.loads(run([portal, "doctor", "--cc", cc]))
                assert probe["python"] == version and probe["ordinary_native"] == probe["typed_callable_native"] == "passed"
                row["checks"]["native_doctor"] = "pass"
                w = root / f"{profile}-{i}"
                w.mkdir()
                examples = w / "examples"
                shutil.copytree(ROOT / "kit/compiler/bundle/examples", examples)
                meter = examples / "meter"
                run([portal, "add", "../interval", "--alias", "rules"], cwd=meter)
                run([portal, "package-check"], cwd=meter)
                run([portal, "test", "--cc", cc, "--cases", "cases.json", "--keep-build"], cwd=meter)
                assert json.loads(run([meter / ".portal/bin/meter",
                                       '{"unit":"pump","cycles":47,"interval":50}'])) == {"unit":"pump","remaining":3}
                row["checks"]["package_meter"] = "pass"
                labels = examples / "labels"
                run([portal, "add-stdlib", "unicode@15.1.0"], cwd=labels)
                run([portal, "add-stdlib", "graphemes@15.1.0"], cwd=labels)
                run([portal, "test", "--cc", cc, "--cases", "cases.json", "--keep-build"], cwd=labels)
                assert run([labels / ".portal/bin/labels", "🎨👩‍🔧a!"]) == "🎨👩‍🔧a\n".encode()
                row["checks"]["unicode_labels"] = "pass"
                for app in ("routing", "wavinfo", "range-scan", "readings", "reachability", "time-window"):
                    dest = w / app
                    shutil.copytree(ROOT / "examples" / app, dest)
                    if app in ("range-scan", "readings"):
                        fixtures = [arg for f in sorted((dest / "fixtures").iterdir())
                                    for arg in ("--fixture", str(f.relative_to(dest)))]
                        run([portal, "test", "--cc", cc, "--cases", "cases.json",
                             *fixtures, "--keep-build"], cwd=dest)
                    else:
                        if app in ("reachability", "time-window"):
                            run([portal, "package-check"], cwd=dest)
                        run([portal, "build", "--cc", cc], cwd=dest)
                        run([python, "-B", dest / "check.py"], cwd=dest)
                    row["checks"][app] = "pass"
                data = w / "fixture"
                exe = w / "app"
                for app, payload, expected in (
                    ("checked-total", b"9223372036854775807 1 -5 3 bad\n", b"9223372036854775805 3 2\n"),
                    ("numeric-counters", b"9 7 -3 4 9 -5 0 10 9 bad\n", b"-3 4\n0 10\n9 2\nrejected 1\n"),
                    ("crc32", bytes(range(256))*271, None),
                ):
                    data.write_bytes(payload)
                    run([portal, "compiler", "build", ROOT / "examples" / app / "main.portal",
                         "--cc", cc, "-o", exe])
                    want = expected if expected is not None else str(zlib.crc32(payload)).encode() + b"\n"
                    assert run([exe, data]) == want
                    row["checks"][app] = "pass"
                run([portal, "compiler", "build", ROOT / "examples/durable-queue/integer-keys.portal",
                     "--cc", cc, "-o", exe])
                state = w / "queue"
                assert run([exe, state, "submit", "1", "9"]) == b"1 9\n"
                assert run([exe, state, "submit", "1", "9"]) == b"1 9\n"
                assert run([exe, state, "take", "2"]) == b"1 9\n"
                assert run([exe, state, "take", "2"]) == b"1 9\n"
                assert run([exe, state, "count"]) == b"0\n"
                row["checks"]["durable_queue"] = "pass"
                # The process supervisor drives an independent command-line tool.
                run([portal, "compiler", "build", ROOT / "examples/manifest-checksums/main.portal",
                     "--cc", cc, "-o", exe])
                files = [w / f"asset {i}.bin" for i in range(8)]
                for i, path in enumerate(files): path.write_bytes(bytes(range(i * 17)))
                expect = b"".join((hashlib.sha256(path.read_bytes()).hexdigest() + "  " + str(path) + "\n").encode() for path in files)
                assert run([exe, *files]) == expect
                row["checks"]["manifest_checksums"] = "pass"
                # Optional host SQLite runtime, qualified on this local host.
                db = w / "inventory.db"
                with sqlite3.connect(db) as con:
                    con.execute("CREATE TABLE movement(sku INTEGER,location TEXT,ts INTEGER,delta INTEGER)")
                    con.executemany("INSERT INTO movement VALUES(?,?,?,?)", [(3,"west",5,7),(3,"west",9,-2),(4,"east",6,99),(7,"west",10,12)])
                con.close()
                old = hashlib.sha256(db.read_bytes()).digest()
                run([portal, "compiler", "build", ROOT / "examples/inventory-report/main.portal",
                     "--cc", cc, "-o", exe])
                assert run([exe, db, "west", 0, 10]) == b"3 5 2\n"
                assert hashlib.sha256(db.read_bytes()).digest() == old
                run([exe, w / "absent.db", "west", 0, 10], expected=2)
                assert not (w / "absent.db").exists()
                row["checks"]["sqlite_inventory_report"] = "pass"
                # This fixture is independent of the compiler's own tests.
                run([python, "-B", ROOT / "qa/impact-fixtures.py", portal])
                row["checks"]["revision_bound_entry_cases"] = "pass"
                run([python, "-B", ROOT / "qa/builtin-discovery.py", home / "current"])
                row["checks"]["builtin_discovery"] = "pass"
                run([python, "-B", ROOT / "qa/call-diagnostics.py", home / "current"])
                row["checks"]["resolved_call_diagnostics"] = "pass"
                run([python, "-B", ROOT / "examples/sensor-width/verify.py", portal, "--cc", cc])
                row["checks"]["fixed_width_sensor_application"] = "pass"
                run([python, "-B", ROOT / "qa/fixed-width-boundaries.py", portal])
                row["checks"]["fixed_width_boundary_refusals"] = "pass"
                run([python, "-B", ROOT / "qa/width-wire-incremental.py", portal, "--cc", cc])
                row["checks"]["width_wire_incremental"] = "pass"
                run([python, "-B", ROOT / "qa/width-format.py", portal, "--cc", cc])
                row["checks"]["fixed_width_formatting"] = "pass"
                run([python, "-B", ROOT / "qa/width-transient-text.py", portal, "--cc", cc])
                row["checks"]["fixed_width_transient_text"] = "pass"
                run([python, "-B", ROOT / "qa/file-slab-native.py", portal, "--cc", cc])
                row["checks"]["immutable_file_slab_lifecycle"] = "pass"
                run([python, "-B", ROOT / "qa/concat-fusion-native.py", portal, "--cc", cc])
                row["checks"]["safe_native_concat_fusion"] = "pass"
                run([python, "-B", ROOT / "qa/native-shared-qualification.py", portal, "--cc", cc])
                row["checks"]["gnu_prepared_shared_and_profile_guard"] = "pass"
                run([python, "-B", ROOT / "qa/namespace-operations.py", portal, "--cc", cc])
                row["checks"]["local_namespace_operations"] = "pass"
                run([python, "-B", ROOT / "qa/bounded-entry.py", portal, "--cc", cc])
                row["checks"]["bounded_regular_entry_read"] = "pass"
                run([python, "-B", ROOT / "qa/map-range-native.py", portal, "--cc", cc])
                row["checks"]["generic_ordered_map_range"] = "pass"
                run([python, "-B", ROOT / "qa/integer-map-native.py", portal, "--cc", cc])
                row["checks"]["generic_native_integer_keys"] = "pass"
                run([python, "-B", ROOT / "qa/integer-reader-lifetime-native.py", portal, "--cc", cc])
                row["checks"]["native_integer_reader_lifetime"] = "pass"
                run([python, "-B", ROOT / "qa/byte-codecs-native.py", portal, "--cc", cc])
                row["checks"]["native_byte_codecs"] = "pass"
                run([python, "-B", ROOT / "qa/f32-native.py", "--portal", portal, "--cc", cc, "--rows", "103"])
                row["checks"]["binary32_numeric_and_signal"] = "pass"
                run([python, "-B", ROOT / "qa/environment.py", portal])
                row["checks"]["runtime_environment_lookup"] = "pass"
                run([python, "-B", ROOT / "qa/native-warning-cache.py", portal, "--cc", cc])
                row["checks"]["native_condition_lowering"] = "pass"
                run([python, "-B", ROOT / "qa/batch-discovery.py", portal])
                row["checks"]["batch_intrinsic_discovery"] = "pass"
                run([python, "-B", ROOT / "kit/install.py", home, "--verify"])
                row["checks"]["installed_inventory_after_use"] = "pass"
                row["seconds"] = round(time.monotonic() - start, 3)
                print(version, profile, support["driver"], len(row["checks"]), "passed", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--python", action="append", type=Path, required=True)
    ap.add_argument("--cc", action="append", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    if a.out.exists():
        ap.error("use a new report path")
    report = dict(schema=1, source_manifest_sha256=hashlib.sha256(
        (ROOT / "kit/compiler/bundle/SHA256SUMS").read_bytes()).hexdigest(), cohorts=[])
    try:
        for python in a.python:
            qualify(python.resolve(strict=True), [x.resolve(strict=True) for x in a.cc], report["cohorts"])
    finally:
        a.out.write_text(json.dumps(report, indent=2) + "\n")

if __name__ == "__main__":
    main()
