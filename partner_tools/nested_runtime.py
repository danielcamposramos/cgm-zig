#!/usr/bin/env python3
"""Bound a cold nested runtime build, then execute it and repeat with the same cache."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]


def run_case(zig, parent, jobs, partitions, timeout):
    # Force a cold compiler-rt so the test cannot pass by skipping the child.
    base = Path(tempfile.mkdtemp(dir=parent, prefix=f"j{jobs}-k{partitions}-"))
    env = dict(os.environ, ZIG_GLOBAL_CACHE_DIR=str(base / "global"),
               ZIG_LOCAL_CACHE_DIR=str(base / "local"), TMPDIR=str(base))
    (base / "root.zig").write_text('const std = @import("std");\npub fn main() void { std.debug.print("nested-runtime-ok", .{}); }\n')
    options = [f"-j{jobs}", "--intern-partitions=" + str(partitions)] if jobs else []
    cmd = [zig, "build-exe", "-fno-llvm", "-fcompiler-rt", "-fsingle-threaded",
           *options, "root.zig", "-femit-bin=probe"]
    print("receipts", base, flush=True)
    for state in ("cold", "warm"):
        start = time.monotonic()
        with (base / (state + ".log")).open("wb") as log:
            with subprocess.Popen(cmd, env=env, cwd=base, stdout=log, stderr=log) as p:
                print(state, "pid", p.pid, flush=True)
                try:
                    rc = p.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
                    raise SystemExit(f"FAIL {state} build exceeded {timeout}s, see {base}")
        if rc:
            raise SystemExit(f"FAIL {state} exit {rc}, see {base}")
        proof = subprocess.run([base / "probe"], cwd=base, capture_output=True, timeout=30)
        if proof.returncode or proof.stderr != b"nested-runtime-ok":
            raise SystemExit(f"FAIL {state} execution in {base}")
        print(f"PASS {state} {time.monotonic()-start:.2f}s", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--zig", required=True, type=Path)
    ap.add_argument("--timeout", default=300, type=int)
    ap.add_argument("--case", action="append", choices=["8/3", "8/4", "1/2", "default"])
    args = ap.parse_args()
    zig = args.zig.resolve(strict=True)
    parent = ROOT / "build-nested"
    parent.mkdir(exist_ok=True)
    subprocess.run([zig, "version"], check=True)
    cases = args.case or ["8/3", "8/4", "1/2", "default"]
    for case in cases:
        jobs, partitions = (None, None) if case == "default" else map(int, case.split("/"))
        run_case(zig, parent, jobs, partitions, args.timeout)
    print(f"cold and warm pairs {len(cases)}/{len(cases)}")


if __name__ == "__main__":
    main()
