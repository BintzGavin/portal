#!/usr/bin/env python3
"""Offline, source-only comparison. Linux, Python 3.9+, existing native toolchains."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import resource
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def executable(value):
    path = shutil.which(value)
    if not path:
        raise argparse.ArgumentTypeError("executable not found: " + value)
    return str(Path(path).resolve())

def run_checked(args, **kwargs):
    result = subprocess.run([str(x) for x in args], capture_output=True, **kwargs)
    if result.returncode:
        raise RuntimeError(f"command failed ({result.returncode}): {result.stderr.decode(errors='replace')}")
    return result

def tree_rss(pid):
    """Linux /proc sampled process-tree RSS; summed RSS may double count pages."""
    seen = set()
    pending = [pid]
    total = 0
    while pending:
        process = pending.pop()
        if process in seen:
            continue
        seen.add(process)
        root = Path("/proc") / str(process)
        try:
            for line in (root / "status").read_text().splitlines():
                if line.startswith("VmRSS:"):
                    total += int(line.split()[1])
                    break
            for task in (root / "task").iterdir():
                try:
                    pending.extend(int(x) for x in (task / "children").read_text().split())
                except (OSError, ValueError):
                    pass
        except (OSError, ValueError):
            pass
    return total

def measured_build(args, cwd, env):
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    started = time.monotonic_ns()
    # Build output may be large. Temporary streams avoid a pipe deadlock.
    with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
        child = subprocess.Popen([str(x) for x in args], cwd=cwd, env=env,
                                 stdout=stdout, stderr=stderr)
        peak = 0
        while child.poll() is None:
            peak = max(peak, tree_rss(child.pid))
            time.sleep(.005)
        rc = child.wait()
        wall = (time.monotonic_ns() - started) / 1e6
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        if rc:
            stderr.seek(0)
            raise RuntimeError(f"build failed ({rc}): {stderr.read().decode(errors='replace')}")
    cpu = 1000 * (after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime)
    return dict(wall_ms=wall, cpu_ms=cpu, sampled_tree_rss_kib=peak)

def medians(samples, fields):
    return {k: statistics.median(s[k] for s in samples) for k in fields}

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--portal", required=True, type=executable,
                    help="existing Portal SDK launcher (RC67 for the recorded comparison)")
    ap.add_argument("--blood", required=True, type=executable,
                    help="existing official Blood 0.0.30 executable")
    ap.add_argument("--blood-clang", required=True, type=executable,
                    help="existing local Clang driver for Blood (recorded 19.1.7)")
    ap.add_argument("--portal-cc", default="gcc", type=executable)
    ap.add_argument("--blood-home", type=Path, help="optional existing Blood HOME with local SDK/pack; never installs")
    ap.add_argument("--out", required=True, type=Path,
                    help="fresh directory for generated data, builds and results")
    ap.add_argument("--quick", action="store_true", help="one clean build and three runtime pairs per case")
    ap.add_argument("--verify-only", action="store_true", help="one clean build per app/language; no timing series")
    a = ap.parse_args()
    require(sys.platform.startswith("linux"), "this runner requires Linux")
    if a.blood_home:
        require(a.blood_home.is_dir(), "--blood-home must be an existing directory")
    out = a.out.resolve()
    require(not out.exists(), "--out must be a fresh path")
    out.mkdir(parents=True)
    work = out / "work"
    work.mkdir()
    for line in (ROOT / "source-hashes.sha256").read_text().splitlines():
        digest, rel = line.split(None, 1)
        require(sha(ROOT / rel) == digest, "authored source drift: " + rel)
    for dirname in ("portal", "blood-ingest", "blood-bundle"):
        shutil.copytree(ROOT / dirname, work / dirname)
    for script, generated, frozen in (
        ("freeze.py", "cases.json", "frozen-cases.json"),
        ("supplement.py", "supplement-cases.json", "frozen-supplement-cases.json"),
    ):
        run_checked([sys.executable, ROOT / script], cwd=work)
        require((work / generated).read_bytes() == (ROOT / frozen).read_bytes(),
                "fixture generator differs from the frozen manifest: " + generated)
    original = json.loads((work / "cases.json").read_text())
    supplement = json.loads((work / "supplement-cases.json").read_text())
    all_cases = []
    for c in original:
        folder = work / "fixtures" / c["name"]
        for name, digest in c["hashes"].items():
            require(sha(folder / name) == digest, "fixture hash mismatch")
        for alias, target in c["aliases"]:
            require(os.readlink(folder / alias) == target, "symlink fixture mismatch")
        all_cases.append((c, folder, [folder / name for name in c["args"]]))
    for c in supplement:
        folder = work / "supplement" / c["name"]
        require(sha(folder / "input") == c["input_sha"], "supplement input mismatch")
        all_cases.append((c, folder, [folder / "input"]))
    for c, folder, _ in all_cases:
        require(sha(folder / "oracle") == c["oracle_sha"], "oracle hash mismatch")

    env = dict(os.environ)
    env["BLOOD_THREADS"] = "4"
    blood_env = dict(env, BLOOD_OFFLINE="1", BLOOD_TOOLCHAIN="local",
                     BLOOD_CC=a.blood_clang, BLOOD_CPU="generic", BLOOD_JOBS="1")
    if a.blood_home:
        blood_env["HOME"] = str(a.blood_home.resolve())
    # The runner never installs packages or invokes a network provider.
    portal_version = run_checked([a.portal, "--version"], env=env).stdout.decode().strip()
    blood_version = run_checked([a.blood, "--version"], env=blood_env).stdout.decode().strip()
    require(portal_version.startswith("1.22.0-rc.67"), "expected RC67; this is a frozen comparison")
    require("0.0.30" in blood_version, "expected Blood 0.0.30")
    provenance = dict(portal=portal_version, blood=blood_version,
                      portal_cc=run_checked([a.portal_cc, "--version"]).stdout.decode().splitlines()[0],
                      blood_clang=run_checked([a.blood_clang, "--version"]).stdout.decode().splitlines()[0],
                      portal_launcher_sha256=sha(Path(a.portal)),
                      portal_cc_sha256=sha(Path(a.portal_cc)),
                      python_version=sys.version.split()[0],
                      blood_executable_sha256=sha(Path(a.blood)),
                      blood_clang_sha256=sha(Path(a.blood_clang)),
                      blood_threads=4, blood_build_jobs=1, os=sys.platform,
                      source_manifest_sha256=sha(ROOT / "source-hashes.sha256"))
    inventory = Path(a.portal).parents[1] / "SHA256SUMS"
    if inventory.is_file():
        provenance["portal_sdk_inventory_sha256"] = sha(inventory)
    print(json.dumps(provenance, sort_keys=True), flush=True)
    bins = out / "bin"
    bins.mkdir()
    strip = executable("strip")
    wait4 = bins / "wait4"
    run_checked([a.portal_cc, "-O2", ROOT / "wait4.c", "-o", wait4])
    executions = 0

    def verify(task, binary):
        nonlocal executions
        count = 0
        for c, folder, arguments in all_cases:
            if c["task"] != task:
                continue
            result = subprocess.run([binary, *arguments], env=env, capture_output=True, timeout=30)
            require((result.returncode, result.stdout, result.stderr) ==
                    (c["rc"], (folder / "oracle").read_bytes(), b""),
                    f"oracle mismatch {task}/{c['name']} ({binary.name})")
            count += 1
        result = subprocess.run([binary], env=env, capture_output=True, timeout=3)
        require((result.returncode, result.stdout, result.stderr) == (1, b"", b""),
                "wrong-argc behavior mismatch")
        count += 1
        executions += count
        return count

    build_reps = 1 if a.quick or a.verify_only else 3
    runtime_reps = 3 if a.quick else 21
    rng = random.Random(51982)
    plan = [(task, lang, i) for task in ("ingest", "bundle")
            for lang in ("portal", "blood") for i in range(build_reps)]
    rng.shuffle(plan)
    builds = []
    for task, lang, rep in plan:
        binary = bins / f"{lang}-{task}-{rep}"
        if lang == "portal":
            args = [a.portal, "compiler", "build", work / "portal" / f"{task}.portal",
                    "--cc", a.portal_cc, "--opt", "O2", "-o", binary]
            result = measured_build(args, work, env)
        else:
            with tempfile.TemporaryDirectory(prefix="blood-db-") as db, \
                 tempfile.TemporaryDirectory(prefix="blood-cache-") as cache:
                fresh = dict(blood_env, BLOOD_CACHE_DIR=cache)
                args = [a.blood, "--db", db, "build", "--release", "--opt", "2",
                        "--lto", "off", "--offline", "-o", binary]
                result = measured_build(args, work / f"blood-{task}", fresh)
        n = verify(task, binary)
        stripped = binary.with_name(binary.name + "-stripped")
        run_checked([strip, "-o", stripped, binary])
        n += verify(task, stripped)
        row = dict(task=task, lang=lang, rep=rep, bytes=binary.stat().st_size,
                   stripped_bytes=stripped.stat().st_size, sha256=sha(binary),
                   stripped_sha256=sha(stripped), native_oracles=n, **result)
        builds.append(row)
        (out / "builds.json").write_text(json.dumps(builds, indent=2) + "\n")
        print("build", lang, task, rep, round(result["wall_ms"], 2),
              "ms", row["stripped_bytes"], "bytes", n, "exact oracles", flush=True)

    # Actual non-regular path controls, outside the generated immutable fixtures.
    file_types = []
    with tempfile.TemporaryDirectory(prefix="file-types-", dir=out) as temp:
        d = Path(temp)
        (d / "directory").mkdir()
        os.mkfifo(d / "fifo")
        (d / "dangling").symlink_to("missing")
        for task in ("ingest", "bundle"):
            for lang in ("portal", "blood"):
                for name in ("directory", "fifo", "dangling"):
                    binary = bins / f"{lang}-{task}-0-stripped"
                    result = subprocess.run([binary, d / name], env=env,
                                            capture_output=True, timeout=3)
                    require((result.returncode, result.stdout, result.stderr) == (2, b"", b""),
                            "non-regular input mismatch: " + name)
                    file_types.append(dict(task=task, lang=lang, case=name, rc=2))
    (out / "file-types.json").write_text(json.dumps(file_types, indent=2) + "\n")
    runtimes = []
    names = {"ingest-small", "ingest-dense", "ingest-skew", "ingest-boundary",
             "bundle-small", "bundle-large", "bundle-maxcount", "bundle-maxpayload",
             "bundle-exact-cap"}
    if not a.verify_only:
        for c, _, arguments in all_cases:
            if c["name"] not in names:
                continue
            by = {lang: [] for lang in ("portal", "blood")}
            for _ in range(runtime_reps):
                order = list(by)
                rng.shuffle(order)
                for lang in order:
                    binary = bins / f"{lang}-{c['task']}-0-stripped"
                    started = time.monotonic_ns()
                    result = subprocess.run([wait4, binary, *arguments], env=env,
                                            stdout=subprocess.DEVNULL,
                                            stderr=subprocess.PIPE, timeout=30)
                    wall = (time.monotonic_ns() - started) / 1e6
                    require(result.returncode == 0, "timed executable failed")
                    rss, cpu = result.stderr.split()
                    by[lang].append(dict(cpu_ms=float(cpu), wall_ms=wall, peak_rss_kib=int(rss)))
            median = {lang: medians(samples, ("cpu_ms", "wall_ms", "peak_rss_kib"))
                      for lang, samples in by.items()}
            runtimes.append(dict(case=c["name"], samples=by, medians=median))
            print("runtime", c["name"], median, flush=True)
    (out / "runtime.json").write_text(json.dumps(runtimes, indent=2) + "\n")
    summary = dict(provenance=provenance, build_reps=build_reps,
                   runtime_reps=0 if a.verify_only else runtime_reps,
                   native_oracle_invocations=executions, file_type_invocations=len(file_types))
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, sort_keys=True), flush=True)

if __name__ == "__main__":
    main()
