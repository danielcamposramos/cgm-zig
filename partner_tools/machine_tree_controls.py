#!/usr/bin/env python3
"""Test a machine tree renderer using private scratch inputs and both line modes."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def snapshot(root):
    return {p.relative_to(root): (p.read_bytes(), p.stat().st_mtime_ns)
            for p in root.rglob("*") if p.is_file()}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--renderer", required=True, type=Path)
    renderer = ap.parse_args().renderer.resolve(strict=True)
    scratch = ROOT / "build-renderer"
    scratch.mkdir(exist_ok=True)
    base = Path(tempfile.mkdtemp(dir=scratch))
    print("receipts", base)
    failed, count = [], 0

    def record(label, ok):
        nonlocal count
        count += 1
        if not ok:
            failed.append(label)
        print("PASS" if ok else "FAIL", label)

    for mode in ("keep", "compact"):
        src = base / ("example " + mode)
        tree = src / "machine"
        (src / "slice").mkdir(parents=True)
        (src / "slice/a.zig").write_text("// example\nconst a = 123; // note\n")
        (src / "slice/b.zig").write_text("pub const b = 42;\n")
        (src / "slice/value.zon").write_text(".{}\n")

        def run(tag, dest, *flags):
            p = subprocess.run([renderer, "--root", src, "--dir", "slice",
                                "--mode", mode, "--out", dest, *flags],
                               capture_output=True, timeout=30)
            (base / f"{mode}-{tag}.log").write_bytes(p.stdout + p.stderr)
            return p

        p = run("initial", tree, "--verify")
        record(mode + " render", p.returncode == 0)
        if p.returncode:
            continue
        initial = snapshot(tree)
        p = run("check", tree, "--check")
        record(mode + " clean read-only", p.returncode == 0 and initial == snapshot(tree))
        missing = base / ("missing-" + mode)
        p = run("absent", missing, "--check")
        record(mode + " absent read-only", p.returncode != 0 and not missing.exists())
        manifest = json.loads((tree / "MANIFEST.json").read_text())
        manifest["files"][0]["src_sha256"] = "a" * 64
        bad_manifest = json.dumps(manifest).encode()
        cases = [
            ("token", "slice/a.zig", lambda b: b.replace(b"123", b"999"), b"MISMATCH"),
            ("column", "slice/a.zig", lambda b: b.replace(b"123", b" 123"), b"MISMATCH"),
            ("growing", "slice/a.zig", lambda b: b" " * 128 + b, b"RENDER MISMATCH"),
            ("comments", "hr/slice/a.zig.md", lambda b: b + b"extra", b"MISMATCH"),
            ("map", "slice/a.zig.linemap", lambda b: b[:-1] + bytes([b[-1] ^ 1]), b"MISMATCH"),
            ("mirror", "slice/value.zon", lambda b: b + b" ", b"MISMATCH"),
            ("manifest", "MANIFEST.json", lambda _: bad_manifest, b"MISMATCH"),
        ]
        for name, relative, change, why in cases:
            target = tree / relative
            old = target.read_bytes()
            try:
                target.write_bytes(change(old))
                before = snapshot(tree)
                p = run(name, tree, "--check")
                record(mode + " " + name, p.returncode == 1 and why in p.stdout + p.stderr
                       and before == snapshot(tree) and target.read_bytes() != old)
            finally:
                target.write_bytes(old)
        for name, relative in (("hr", "hr/slice/b.zig.md"), ("map", "slice/b.zig.linemap")):
            path = tree / relative
            aside = base / ("retained-" + mode + "-" + name)
            path.rename(aside)
            try:
                before = snapshot(tree)
                p = run("missing-" + name, tree, "--check")
                record(mode + " missing " + name, p.returncode == 2 and relative.encode() in p.stderr
                       and before == snapshot(tree))
            finally:
                aside.rename(path)
        record(mode + " restored", run("restored", tree, "--check").returncode == 0)
        # A path with punctuation also exercises the manifest encoder.
        quoted = src / 'machine "quoted"'
        p = run("quoted", quoted, "--verify")
        try:
            data = json.loads((quoted / "MANIFEST.json").read_bytes())
            valid = p.returncode == 0 and data["out"] == str(quoted)
        except (OSError, ValueError, KeyError):
            valid = False
        record(mode + " JSON path", valid)

        # Check directory ownership before even the first output is written.
        link = base / ("alias-" + mode)
        link.symlink_to(src, target_is_directory=True)
        before = snapshot(src)
        p = run("root-link", link, "--verify")
        record(mode + " output alias", p.returncode != 0 and before == snapshot(src))

        sibling = base / ("redirect-" + mode)
        sibling.mkdir()
        (sibling / "slice").symlink_to(src / "slice", target_is_directory=True)
        before = snapshot(src)
        p = run("child-link", sibling, "--verify")
        record(mode + " child alias", p.returncode != 0 and before == snapshot(src))
        for tag, options in (("parent", ["--dir", "../"]), ("absolute", ["--dir", str(src)])):
            before = snapshot(src)
            p = run(tag, tree, "--check", *options)
            record(mode + " reject " + tag, p.returncode != 0 and b"--dir" in p.stderr
                   and before == snapshot(src))
        p = run("tokens", missing, "--tokenize-only")
        record(mode + " tokenize read-only", p.returncode == 0 and not missing.exists()
               and b"tokenize_only files=2" in p.stdout)
        p = run("mixed", tree, "--check", "--tokenize-only")
        record(mode + " conflicting modes", p.returncode != 0 and b"--check" in p.stderr)

        # A disposable root without symlinks. Never test this against real source.
        before = snapshot(src)
        p = run("overlap", src, "--verify")
        record(mode + " refuse in-place", p.returncode != 0 and before == snapshot(src))

    print(f"checks {count - len(failed)}/{count}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
