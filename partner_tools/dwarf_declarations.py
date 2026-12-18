#!/usr/bin/env python3
"""Check the ELF writer on x86-64 Linux or the dSYM on Intel macOS.

Use --macho with Apple tools on the Mac. --binary checks a trusted native
executable after a cross-build. Executing the program, verifying the stream,
resolving a symbol and checking the source declarations are independent.
"""
import argparse
from collections import Counter
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "partner_tools/fixtures/dwarf_declarations.zig"


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def parse_unit(text):
    matches = [cu for cu in text.split("Compile Unit:")[1:]
               if re.search(r'DW_AT_name\s+\("dwarf_declarations\.zig"\)', cu)]
    require(len(matches) == 1, "expected exactly one declaration fixture unit")
    entries = {}
    for match in re.finditer(r"^(0x[\da-f]+): +DW_TAG_(\w+)(.*?)(?=\n0x|\Z)",
                             matches[0], re.M | re.S):
        key = int(match[1], 16)
        require(key not in entries, f"duplicate entry {key:#x}")
        entries[key] = (match[2], match[3])
    return entries


def inspect(entries):
    expected = {
        ("Alias", "imported_declaration"): 3,
        ("Node", "structure_type"): 3,
        ("Code", "enumeration_type"): 3,
        ("Payload", "union_type"): 3,
        ("Choice", "imported_declaration"): 3,
        ("Mixed", "imported_declaration"): 2,
        ("Mixed", "variable"): 1,
        ("bias", "variable"): 3,
        ("seen", "variable"): 3,
        ("inspect", "subprogram"): 3,
    }
    lines = {}
    for num, line in enumerate(SOURCE.read_text().splitlines(), 1):
        name = re.match(r"        (?:const|var|noinline fn) (\w+)\b", line)
        if name:
            lines[name[1]] = num
    uses, origins = Counter(), {}
    links = {}
    for key, (tag, attrs) in entries.items():
        ref = re.search(r"DW_AT_specification\s*\((0x[\da-f]+)", attrs)
        if not ref:
            continue
        address = int(ref[1], 16)
        require(address in entries, f"unresolved declaration {address:#x}")
        target_tag, target_attrs = entries[address]
        require(tag == target_tag, f"incompatible declaration at {key:#x}")
        name = re.search(r'DW_AT_name\s*\("([^"]+)"\)', target_attrs)
        if not name or name[1] not in lines:
            continue
        pair = name[1], tag
        line = re.search(r"DW_AT_decl_line\s*\((\d+)\)", target_attrs)
        require(line and int(line[1]) == lines[name[1]], f"wrong source line for {pair}")
        require(re.search(r"DW_AT_declaration\s*\(true\)", target_attrs), f"missing declaration for {pair}")
        require(origins.setdefault(pair, address) == address, f"duplicate origin for {pair}")
        uses[pair] += 1
        links[pair] = key, ref[1]
    require(uses == expected, f"declared instance counts differ: {uses}")
    return links


def verify_dwarf(path, dump):
    verification = subprocess.run([dump, "--verify", path], text=True, capture_output=True, timeout=120)
    report = verification.stdout + verification.stderr
    require(verification.returncode == 0 and "No errors." in report, report[-650:])


def dump_clean(command):
    result = subprocess.run(command, text=True, capture_output=True, timeout=120)
    require(result.returncode == 0 and not result.stderr, (command, result.stderr[:650]))
    return result.stdout


def check_addresses(path, debug, dump, nm):
    # --verify omits .debug_aranges. A premature terminator can hide all
    # remaining ranges in a CU even when the verifier reports success.
    aranges = dump_clean([dump, "--debug-aranges", debug])
    require("Address Range Header:" in aranges, "missing address tables")
    ranges = [(int(begin, 16), int(end, 16)) for begin, end in
              re.findall(r"\[(0x[0-9a-f]+), (0x[0-9a-f]+)\)", aranges)]
    symbols = dump_clean([nm, "-n", path])
    matches = re.findall(r"^([0-9a-fA-F]+) \S _?(dwarf_declarations\.Family\([^\n]+\)\.inspect)$",
                         symbols, re.M)
    require(len(matches) == 3 and len({addr for addr, _ in matches}) == 3, matches)
    line, = (i for i, s in enumerate(SOURCE.read_text().splitlines(), 1) if "noinline fn inspect" in s)
    for addr, name in matches:
        pc = int(addr, 16)
        require(sum(begin <= pc < end for begin, end in ranges) == 1, (name, addr))
        hit = dump_clean([dump, "--lookup=0x" + addr, debug])
        require(name in hit and re.search(rf"Line info: .*{re.escape(SOURCE.name)}.*line {line}\b", hit),
                (name, addr, hit[-400:]))


def validate(path, dump, nm, macho):
    result = subprocess.run([path], capture_output=True, timeout=30)
    require((result.returncode, result.stdout, result.stderr) == (0, b"", b"28\n"),
            (path, result.returncode, result.stderr[:200]))
    debug = path
    if macho:
        debug = Path(str(path) + ".dSYM") / "Contents" / "Resources" / "DWARF" / path.name
        ids = [re.findall(r"^UUID: ([0-9a-fA-F-]+) \(x86_64\)", dump_clean([dump, "--uuid", p]), re.M)
               for p in (path, debug)]
        require(len(ids[0]) == 1 and ids[0] == ids[1], ("missing or mismatched UUID", ids))
    verify_dwarf(debug, dump)
    check_addresses(path, debug, dump, nm)
    text = dump_clean([dump, "--debug-info", debug])
    entries = parse_unit(text)
    links = inspect(entries)
    # Name and line still match after this edit. The two DWARF tags differ.
    key, old = links["Mixed", "variable"]
    _, wrong = links["Mixed", "imported_declaration"]
    tag, attrs = entries[key]
    entries[key] = tag, attrs.replace(old, wrong, 1)
    try:
        inspect(entries)
    except ValueError as err:
        require("incompatible declaration" in str(err), err)
    else:
        raise ValueError("a mismatched specification escaped validation")
    print(f"PASS {path.name}: result 28, full DWARF, three source lookups, 27 instances, 10 declarations, retarget refused")


def check_unwind(z, dump, nm, work):
    source = SOURCE.with_name("dwarf_unwind.zig")
    lines = source.read_text().splitlines()
    frames = []
    for needle, name in (("std.debug.dumpCurrentStackTrace", "live"), ("Family(u32).live(", "main")):
        line, = (i for i, text in enumerate(lines, 1) if needle in text)
        frames.append(re.compile(rf"{re.escape(source.name)}:{line}:\d+: .* in {name} \("))
    counts = {}
    for option in ("--no-gc-sections", "--gc-sections"):
        exe = work / ("unwind-" + option[2:])
        subprocess.run([z, "build-exe", "-j3", "-fno-llvm", "-Odebug", option,
                        "-target", "x86_64-linux-musl", "-mcpu", "baseline",
                        source, "-femit-bin=" + str(exe)], cwd=work, check=True, timeout=600)
        result = subprocess.run([exe], text=True, capture_output=True, check=True, timeout=30)
        trace = result.stderr
        positions = [frame.search(trace) for frame in frames]
        require(all(positions) and positions[0].start() < positions[1].start()
                and "Unwind error" not in trace and trace.endswith("trace returned 42\n"), trace[:1200])
        verify_dwarf(exe, dump)
        symbols = subprocess.check_output([nm, "--defined-only", exe], text=True, timeout=60)
        counts[option] = len(re.findall(r"^[\da-fA-F]+ t ", symbols, re.M))
    # A root that kept every target reachable would also restore the trace.
    require(0 < counts["--gc-sections"] < counts["--no-gc-sections"], counts)
    print("PASS self unwind live -> main, result 42, local text symbols", counts)


def check_tls(z, assembler, objcopy, work):
    obj = work / "tls.o"
    binary = work / "tls"
    probe = work / "tls.bytes"
    subprocess.run([assembler, "cc", "-target", "x86_64-linux-musl", "-c",
                    SOURCE.with_name("discarded_tls.s"), "-o", obj], cwd=work, check=True, timeout=120)
    subprocess.run([z, "build-exe", "-j2", "-target", "x86_64-linux-musl", "-Odebug", "-fno-llvm",
                    "-fno-lld", "-fno-compiler-rt", "--gc-sections", "-fentry=_start", obj,
                    "-femit-bin=" + str(binary)], cwd=work, check=True, timeout=180)
    subprocess.run([objcopy, "--dump-section", ".debug_tls_probe=" + str(probe), binary,
                    work / "tls.copy"], check=True, timeout=30)
    data = probe.read_bytes()
    require(data == bytes.fromhex("00000000 26594131 0000000000000000 18281827"), f"discarded DTPOFF32/64 wrote {data.hex()}")
    print("PASS DTPOFF32 and DTPOFF64 preserved both adjacent words")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--binary", type=Path, help="existing trusted fixture executable to run")
    source.add_argument("--zig", type=Path, help="path to the compiler")
    p.add_argument("--assembler-zig", type=Path, help="assemble the probe separately for an LLVM-free compiler")
    p.add_argument("--macho", action="store_true", help="check the Intel Mac executable and its dSYM")
    p.add_argument("--nm")
    p.add_argument("--objcopy", default="llvm-objcopy-22")
    p.add_argument("--dwarfdump")
    a = p.parse_args()
    a.nm = a.nm or ("nm" if a.macho else "llvm-nm-22")
    a.dwarfdump = a.dwarfdump or ("dwarfdump" if a.macho else "llvm-dwarfdump-22")
    triple = "x86_64-macos-none" if a.macho else "x86_64-linux-musl"
    if a.binary is not None:
        validate(a.binary.resolve(strict=True), a.dwarfdump, a.nm, a.macho)
        return
    z = a.zig.resolve(strict=True)
    base = ROOT / "build-diagnostics"
    base.mkdir(exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="decl-", dir=base))
    print("receipts", work, flush=True)
    for var, name in (("ZIG_GLOBAL_CACHE_DIR", "global"), ("ZIG_LOCAL_CACHE_DIR", "local"), ("TMPDIR", "tmp")):
        (base / name).mkdir(exist_ok=True)
        os.environ.setdefault(var, str(base / name))
    for mode in ("debug", "safe"):
        for option in ("--gc-sections", "--no-gc-sections"):
            path = work / (mode + "-" + option[2:])
            subprocess.run([z, "build-exe", "-j3", "-fno-llvm", "-O" + mode, option,
                            "-target", triple, "-mcpu", "baseline",
                            SOURCE, "-femit-bin=" + str(path)], cwd=work, check=True, timeout=600)
            validate(path, a.dwarfdump, a.nm, a.macho)
    if a.macho:
        return
    assembler = a.assembler_zig.resolve(strict=True) if a.assembler_zig else z
    check_tls(z, assembler, a.objcopy, work)
    check_unwind(z, a.dwarfdump, a.nm, work)


if __name__ == "__main__":
    main()
