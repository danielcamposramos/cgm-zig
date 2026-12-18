#!/usr/bin/env python3
"""Verify live and discarded addresses with independent ELF readers."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent.parent
C_FILE = ROOT / "partner_tools/fixtures/dwarf_address.c"
TARGETS = ("x86_64-linux-musl", "i386-linux-musl", "aarch64-linux-musl",
           "arm-linux-musleabi", "riscv64-linux-musl")
DEAD = {"dropped", "unused"}
LIVE = {"entry", "retained"}


def require(valid, message):
    if not valid:
        raise RuntimeError(message)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--zig", type=Path, required=True)
    p.add_argument("--clang", default="clang-22")
    p.add_argument("--nm", default="llvm-nm-22")
    p.add_argument("--dump", default="llvm-dwarfdump-22")
    a = p.parse_args()
    zig = a.zig.resolve(strict=True)
    base = ROOT / "build-diagnostics"
    for key, name in (("ZIG_GLOBAL_CACHE_DIR", "global"), ("ZIG_LOCAL_CACHE_DIR", "local"), ("TMPDIR", "tmp")):
        (base / name).mkdir(parents=True, exist_ok=True)
        os.environ.setdefault(key, str(base / name))
    work = Path(tempfile.mkdtemp(prefix="address-", dir=base))
    print("receipts", work, flush=True)

    def run(*cmd, status=0):
        proc = subprocess.run(cmd, cwd=work, text=True, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=180)
        with (work / "commands.log").open("a") as log:
            print(*cmd, "=>", proc.returncode, file=log)
            print(proc.stdout, file=log)
        require(proc.returncode == status,
                f"{cmd} returned {proc.returncode}, expected {status}\n{proc.stdout[:1600]}")
        return proc.stdout

    def verify(image, version, gc):
        listing = run(a.nm, "--defined-only", image)
        symbols = {row.split()[-1] for row in listing.splitlines() if row.strip()}
        expected = LIVE if gc else LIVE | DEAD
        require(symbols & (LIVE | DEAD) == expected, f"{image} unexpected symbols\n{listing}")
        report = run(a.dump, "--verify", image)
        require("No errors." in report and "Verifying unit: 1 / 1" in report, report)
        info = run(a.dump, "--debug-info", image)
        require(f"version = 0x{version:04x}" in info, f"{image} missing DWARF {version}")
        functions = {}
        for die in re.split(r"0x[0-9a-f]+:\s+DW_TAG_", info):
            if not die.startswith("subprogram"):
                continue
            name = re.search(r'DW_AT_name\s+\("([^"]+)"\)', die)
            pc = re.search(r"DW_AT_low_pc\s+\(([^)]+)\)", die)
            require(name and pc, f"{image} missing name or address in {die}")
            functions[name[1]] = pc[1]
        require(functions.keys() == (LIVE | DEAD), f"{image} missing functions {functions}")
        for name, value in functions.items():
            if gc and name in DEAD:
                require(value == "dead code", f"{image} discarded {name} got {value}")
            else:
                require(int(value, 16) > 0, f"{image} live {name} has no address")

    # A valid exit alone missed an empty i386 object. Check symbols and
    # link a caller that can find the export only through the archive index.
    (work / "semantic.zig").write_text("pub fn main() void {}\n")
    (work / "value.zig").write_text("export fn value(x: u32) u32 { return x; }\n")
    (work / "caller.c").write_text("extern unsigned value(unsigned);\nunsigned entry(void) { return value(42); }\n")
    for triple in ("x86-linux-musl", "arm-linux-musleabi"):
        cpu = triple.split("-")[0]
        common = ["-j2", "-target", triple, "-fno-compiler-rt", "-fno-ubsan-rt",
                  "-fllvm", "-fno-lld", "-fno-new-linker"]
        obj, lib, caller = cpu + ".o", cpu + ".a", cpu + "-caller.o"
        run(zig, "build-obj", *common, "value.zig", "-femit-bin=" + obj)
        run(zig, "build-lib", *common, "value.zig", "-femit-bin=" + lib)
        run(zig, "build-exe", *common, "semantic.zig", "-fno-emit-bin")
        result = run(zig, "build-lib", *common, "-dynamic", "value.zig", "-femit-bin=" + cpu + ".so", status=1)
        require("original ELF linker does not support final links for " + cpu in result, result)
        require(not (work / (cpu + ".so")).exists(), "unexpected shared library")
        run(a.clang, "--target=" + triple.replace("x86-", "i386-"), "-ffreestanding",
            "-c", "caller.c", "-o", caller)
        for file in (obj, lib):
            listing = run(a.nm, "--defined-only", file)
            require(re.search(r"(?m) T value$", listing), f"missing export in {file}\n{listing}")
            run(zig, "ld.lld", "-static", "-e", "entry", caller, file, "-o", file + ".linked")
        result = run(zig, "build-obj", *common, obj, caller, "-femit-bin=" + cpu + "-combined.o", status=1)
        require("can only preserve a single object" in result, result[:900])
        print(f"PASS {cpu} export, archive lookup, semantic check and refusal to drop a second input")

    count = controls = refused = 0
    for triple in TARGETS:
        arch = triple.split("-")[0]
        opts = ["-j2", "-Odebug", "-fno-compiler-rt", "-fno-ubsan-rt", "-target", triple.replace("i386-", "x86-")]
        link = [zig, "build-exe", *opts, "-fentry=entry", "--verbose-link"]
        for version in (4, 5):
            stem = f"{arch}-{version}"
            obj = stem + ".o"
            run(a.clang, "--target=" + triple, "-gdwarf-" + str(version), "-g", "-ffunction-sections",
                "-O0", "-ffreestanding", *(["-mno-relax"] if arch == "riscv64" else []),
                "-c", C_FILE, "-o", obj)
            for linker in ("-flld", "-fno-lld"):
                if linker == "-fno-lld" and arch in ("arm", "i386"):
                    result = run(*link, linker, "-fno-new-linker", obj, "-femit-bin=" + stem, status=1)
                    cpu = "x86" if arch == "i386" else arch
                    require(f"original ELF linker does not support final links for {cpu}" in result, result)
                    require(not (work / stem).exists(), f"{stem} refused but emitted")
                    refused += 1
                    continue
                for gc in (True, False):
                    image = f"{stem}{linker}-{'gc' if gc else 'keep'}"
                    flags = [linker] if linker == "-flld" else [linker, "-fno-new-linker"]
                    args = run(*link, *flags, "--gc-sections" if gc else "--no-gc-sections",
                               obj, "-femit-bin=" + image)
                    if linker == "-flld":
                        for section in ("info", "addr"):
                            flag = f"dead-reloc-in-nonalloc=.debug_{section}="
                            require(args.count(flag) == int(gc), f"{image} flags\n{args[:900]}")
                    verify(image, version, gc)
                    count += 1

            # Hold target, object and garbage collection constant. Force the old
            # wrong value through the LLD driver and demand the range error.
            bad = stem + "-zero"
            run(zig, "ld.lld", "-static", "-e", "entry", "--gc-sections", obj,
                "-z", "dead-reloc-in-nonalloc=.debug_info=0", "-z", "dead-reloc-in-nonalloc=.debug_addr=0",
                "-o", bad)
            failure = run(a.dump, "--verify", bad, status=1)
            require("overlapping" in failure, failure[:600])
            controls += 1
        args = run(*link, "-flld", "-fstrip", "--gc-sections", obj, "-femit-bin=" + arch + "-strip")
        require("dead-reloc-in-nonalloc" not in args, args)
        print(f"PASS {arch} DWARF 4 and 5, live and dead, no marker options when stripped")
    print(f"PASS {count} images, {controls} wrong-address controls, {refused} named refusals")


if __name__ == "__main__":
    main()
