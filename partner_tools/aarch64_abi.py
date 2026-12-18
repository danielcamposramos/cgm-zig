#!/usr/bin/env python3
"""Exercise the AArch64 integer calling convention with independent C code."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "partner_tools/fixtures"
TARGET = "aarch64-linux-musl"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--zig", type=Path, required=True)
    p.add_argument("--clang", default="clang-22")
    p.add_argument("--linker", default="ld.lld-22")
    p.add_argument("--runner", default="qemu-aarch64")
    a = p.parse_args()
    zig = a.zig.resolve(strict=True)
    base = ROOT / "build-diagnostics"
    for key, name in (("ZIG_GLOBAL_CACHE_DIR", "global"), ("ZIG_LOCAL_CACHE_DIR", "local"), ("TMPDIR", "tmp")):
        (base / name).mkdir(parents=True, exist_ok=True)
        os.environ.setdefault(key, str(base / name))
    work = Path(tempfile.mkdtemp(prefix="abi-", dir=base))
    print("receipts", work, flush=True)

    def run(*args, expected=0):
        proc = subprocess.run(args, cwd=work, text=True, capture_output=True, timeout=180)
        if proc.returncode != expected:
            raise RuntimeError(f"{args} returned {proc.returncode}, expected {expected}\n{proc.stderr[:1800]}")

    for c_obj, define in (("check.o", []), ("control.o", ["-DWRONG_EXPECTATION"])):
        run(a.clang, "--target=" + TARGET, "-ffreestanding", "-fno-stack-protector", "-O2",
            *define, "-c", FIXTURES / "aarch64_abi.c", "-o", c_obj)
    for mode in ("debug", "safe", "small", "fast"):
        obj = mode + ".o"
        run(zig, "build-obj", "-j2", "-target", TARGET, "-mcpu", "baseline", "-O" + mode,
            "-fno-stack-check", "-fno-stack-protector", "-fno-compiler-rt", "-fno-ubsan-rt",
            "-fno-llvm", FIXTURES / "aarch64_abi.zig", "-femit-bin=" + obj)
        for c_obj, expected in (("check.o", 0), ("control.o", 45)):
            exe = work / (mode + "-" + Path(c_obj).stem)
            run(a.linker, "-static", "-e", "_start", c_obj, obj, "-o", exe)
            run(a.runner, exe, expected=expected)
        print(f"PASS {mode} C and Zig calls, split fields, aggregate return, stack slots, packed words, both branches, negative control")


if __name__ == "__main__":
    main()
