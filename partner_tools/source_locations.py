#!/usr/bin/env python3
"""Verify source locations through an actual rendered tree and compiler."""
import argparse
from pathlib import Path
import resource
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = """//! One declaration shared by both line modes.
// first comment
// second comment
pub fn main() void {
    // A location must survive compaction.
    const bad: u8 = @as(u32, 300); // original line
    _ = bad;
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zig", required=True, type=Path)
    parser.add_argument("--renderer", required=True, type=Path)
    opts = parser.parse_args()
    zig, renderer = (p.resolve(strict=True) for p in (opts.zig, opts.renderer))
    resource.setrlimit(resource.RLIMIT_CORE, (0, resource.getrlimit(resource.RLIMIT_CORE)[1]))
    base = ROOT / "build-diagnostics"
    base.mkdir(exist_ok=True)
    job = Path(tempfile.mkdtemp(dir=base))
    print("receipts", job)
    src = job / "author" / "program" / "main.zig"
    src.parent.mkdir(parents=True)
    src.write_text(SOURCE)
    expected = SOURCE.splitlines()[5]
    passed, total = 0, 0

    def check(name, mode, path, refusal=None):
        nonlocal passed, total
        p = subprocess.run([zig, "build-exe", "-j2", "-fno-emit-bin", path], cwd=job,
                           capture_output=True, timeout=120)
        text = p.stderr.decode(errors="replace")
        (job / f"{mode}-{name}.log").write_bytes(p.stdout + p.stderr)
        if refusal is None:
            ok = (p.returncode == 1 and "author/program/main.zig:6:21: error:" in text
                  and expected in text and "integer value '300'" in text)
        else:
            ok = p.returncode != 0 and "line map" in text and refusal in text
        total += 1
        passed += int(ok)
        print("PASS" if ok else "FAIL", mode, name, "exit", p.returncode)

    for mode in ("keep", "compact"):
        out = job / mode
        subprocess.run([renderer, "--root", src.parents[1], "--dir", "program",
                        "--out", out, "--mode", mode, "--verify", "--quiet"], check=True)
        rendered = out / "program" / "main.zig"
        if mode == "compact" and len(rendered.read_text().splitlines()) >= 6:
            raise ValueError("failed to move diagnostic off its original line")
        check("clean", mode, rendered)
        sidecar = rendered.with_suffix(".zig.linemap")
        original = sidecar.read_bytes()
        magic, version, kind = struct.unpack_from("<8sII", original)
        if (magic, version, kind) != (b"CGMLMAP\0", 1, int(mode == "compact")):
            raise ValueError("line map format changed")
        mutations = {"extra": original + b"a", "payload": original[:-1] + bytes([original[-1] ^ 1])}
        if mode == "compact":
            # One bit in the header. The table and its digest stay identical.
            mutations["kind"] = original[:12] + struct.pack("<I", 0) + original[16:]
        for label, body in mutations.items():
            sidecar.write_bytes(body)
            try:
                check(label, mode, rendered, "Corrupt")
            finally:
                sidecar.write_bytes(original)
        saved = sidecar.with_suffix(".saved")
        sidecar.rename(saved)
        try:
            sidecar.mkdir()
            check("unreadable", mode, rendered, "cannot read line map")
        finally:
            if sidecar.is_dir():
                sidecar.rename(saved.with_suffix(".unreadable"))
            saved.rename(sidecar)
        check("restored", mode, rendered)

    print(f"location checks {passed}/{total}")
    return int(passed != total)


if __name__ == "__main__":
    raise SystemExit(main())
