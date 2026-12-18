#!/usr/bin/env python3
"""Compare the build scheduler's account of each decision with actual child arguments."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--zig", type=Path, required=True)
    ap.add_argument("--zig-lib", type=Path, help="Use this source tree's lib during development")
    args = ap.parse_args()
    zig = args.zig.resolve(strict=True)
    base = ROOT / "build-maker"
    base.mkdir(exist_ok=True)
    for key, name in (("ZIG_GLOBAL_CACHE_DIR", "global"), ("ZIG_LOCAL_CACHE_DIR", "local"),
                      ("TMPDIR", "tmp")):
        (base / name).mkdir(exist_ok=True)
        os.environ.setdefault(key, str(base / name))
    job = Path(tempfile.mkdtemp(dir=base))
    print("receipts", job)
    for path in (ROOT / "partner_tools/fixtures/module_ledger").glob("*.zig"):
        shutil.copy(path, job)
    cmd = [zig, "build", "--verbose", "--summary", "all", "-j2"]
    if args.zig_lib:
        cmd.insert(2, "--zig-lib=" + str(args.zig_lib.resolve(strict=True)))
    cases = [
        ([], "layered (default)", "default: keep", None),
        (["--step-order=layered", "--child-jobs=keep"], "layered (given)", "given: keep", None),
        (["--step-order=random", "--child-jobs=1"], "random (given", "-j1 (given)", 1),
        (["--step-order=declared", "--child-jobs=share"], "declared (given)", "derived:", "share"),
    ]
    failed = 0
    for i, (options, order, origin, policy) in enumerate(cases):
        log = job / f"case-{i}.log"
        # Distinct artifact names force an observable child in every case.
        p = subprocess.run([*cmd, *options, f"-Dname=two-modules-{i}"], cwd=job, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=900)
        log.write_bytes(p.stdout)
        output = p.stdout.decode(errors="replace")
        try:
            require(p.returncode == 0, output[-550:])
            require("step order " + order in output, f"wrong step order or origin, expected {order}")
            child, = [line for line in output.splitlines() if "child compilers:" in line]
            require(origin in child, "wrong worker origin " + child)
            if policy == "share":
                m = re.search(r"derived: (\d+) logical CPUs / -j(\d+)", child)
                require(m and int(m[2]) == 2, "missing topology or step width")
                policy = max(1, int(m[1]) // int(m[2]))
                require(f"child compilers: -j{policy} " in child, "reported width")
            compile_line, = [s for s in output.splitlines() if " build-exe " in s and f"two-modules-{i}" in s]
            actual = re.findall(r"(?:^|\s)-j(\d+)(?=\s|$)", compile_line)
            require(actual == ([] if policy is None else [str(policy)]), compile_line[:220])
            p = subprocess.run([job / "zig-out/bin" / f"two-modules-{i}"],
                               cwd=job, capture_output=True, timeout=30)
            require(p.returncode == 0 and p.stderr.strip() == b"11", "incorrect executable output")
            print("PASS", order, origin, "child worker flags", actual)
        except ValueError as problem:
            print("FAIL", problem, "see", log)
            failed += 1
    bad = [("--child-jobs=0", "at least 1"), ("--step-order=unknown", "step-order")]
    for option, phrase in bad:
        p = subprocess.run([*cmd, option], capture_output=True, cwd=job, timeout=180)
        require(p.returncode == 1 and phrase.encode() in p.stderr, option)
    print(f"policies {len(cases) - failed}/{len(cases)}, refusals {len(bad)}/{len(bad)}")
    return int(failed != 0)


if __name__ == "__main__":
    raise SystemExit(main())
