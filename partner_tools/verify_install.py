#!/usr/bin/env python3
"""Verify an installed Zig library against a chosen commit without executing it.

A source checkout supplies the two filters. The compiler and the library may
be on a different OS. When checking a package, get the expected executable
digest from the verified release record, separately from its file manifest.
"""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def suffixes(script, field):
    """Refuse an unfamiliar build rule instead of silently skipping its files."""
    arrays = re.findall(r"\." + field + r"_extensions\s*=\s*&\[_\]\[\]const u8\{([^{}]*)\}", script)
    if len(arrays) != 1:
        raise ValueError(f"expected one {field}_extensions rule, found {len(arrays)}")
    items = []
    for line in arrays[0].splitlines():
        line = line.strip()
        if not line or line.startswith("//"):
            continue
        match = re.fullmatch(r'"([^"\\]+)",', line)
        if not match:
            raise ValueError(f"unknown {field}_extensions entry {line!r}")
        items.append(match[1])
    if not items:
        raise ValueError(f"empty {field}_extensions rule")
    return tuple(items)


def git_blob(data, algorithm):
    tag = f"blob {len(data)}\0".encode()
    digest = hashlib.new(algorithm, tag)
    digest.update(data)
    return digest.hexdigest()


def wanted(revision):
    if not re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", revision):
        raise ValueError("specify the full compiler source commit")
    actual = git("rev-parse", "--verify", revision + "^{commit}").decode().strip()
    if actual != revision:
        raise ValueError("the compiler revision must identify a commit directly")
    script = git("show", revision + ":build.zig").decode()
    exclude, blank = (suffixes(script, rule) for rule in ("exclude", "blank"))
    algorithm = git("rev-parse", "--show-object-format").decode().strip()
    empty = git_blob(b"", algorithm)
    files = {}
    skipped = emptied = 0
    for row in git("ls-tree", "-rz", revision, "lib").split(b"\0"):
        if not row:
            continue
        header, path = row.decode().split("\t", 1)
        mode, kind, blob = header.split()
        if not path.startswith("lib/") or kind != "blob" or mode not in ("100644", "100755"):
            raise ValueError(f"unexpected source entry {path!r}")
        name = path[4:]
        if name.endswith(exclude):
            skipped += 1
            continue
        if name.endswith(blank):
            emptied += blob != empty
            blob = empty
        files[name] = blob
    if "std/std.zig" not in files:
        raise ValueError("missing std/std.zig in compiler source")
    return files, algorithm, skipped, emptied


def regular_files(root):
    def fail(error):
        raise error

    if root.is_symlink() or not root.is_dir():
        raise ValueError(f"expected a real directory at {root}")
    for parent, dirs, files in os.walk(root, onerror=fail):
        for name in dirs:
            if (Path(parent) / name).is_symlink():
                raise ValueError(f"directory symlink under {parent}: {name}")
        for name in files:
            path = Path(parent) / name
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"expected a regular file at {path}")
            yield path.relative_to(root).as_posix(), path


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as fp:
        for chunk in iter(lambda: fp.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def compare(label, expected, actual):
    if expected == actual:
        return
    bad = sorted(k for k in expected.keys() | actual.keys() if expected.get(k) != actual.get(k))
    raise ValueError(f"{label} mismatches {len(bad)}/{len(expected.keys() | actual.keys())}, "
                     f"first paths {bad[:5]}")


def check_library(root, expected, algorithm):
    actual, digests = {}, {}
    for name, file in regular_files(root):
        data = file.read_bytes()
        actual[name] = git_blob(data, algorithm)
        digests[name] = hashlib.sha256(data).hexdigest()
    compare("installed library", expected, actual)
    listing = hashlib.sha256()
    for name in sorted(digests):
        listing.update(f"{digests[name]}  {name}\n".encode())
    return listing.hexdigest()


def check_package(prefix, compiler_sha):
    files = dict(regular_files(prefix))
    for required in ("bin/zig", "lib/zig/std/std.zig", "LICENSE", "README.txt", "MANIFEST.sha256"):
        if required not in files:
            raise ValueError(f"package missing {required}")
    expected = {}
    for line in files.pop("MANIFEST.sha256").read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"([a-f0-9]{64})  (.+)", line)
        if not match or match[2] in expected:
            raise ValueError(f"bad or duplicate manifest row {line!r}")
        expected[match[2]] = match[1]
    if expected.get("bin/zig") != compiler_sha:
        raise ValueError("compiler digest disagrees with the release record")
    if not files["bin/zig"].stat().st_mode & 0o111:
        raise ValueError("compiler has no executable bit")
    compare("package manifest", expected, {k: sha256(f) for k, f in files.items()})
    return len(files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True, help="full Git id of the compiler sources")
    parser.add_argument("--prefix", type=Path, required=True, help="parent of bin/zig and lib/zig")
    parser.add_argument("--compiler-sha256", help="require and check the entire unpacked release package")
    args = parser.parse_args()
    expected, algorithm, skipped, emptied = wanted(args.revision)
    if (args.prefix / "lib").is_symlink():
        raise ValueError("expected a real lib directory")
    digest = check_library(args.prefix / "lib/zig", expected, algorithm)
    if args.compiler_sha256 is not None:
        count = check_package(args.prefix, args.compiler_sha256)
        print(f"Package manifest verified {count}/{count}")
    print(f"Library verified {len(expected)}/{len(expected)}, {skipped} excluded, "
          f"{emptied} contents omitted by upstream install filters")
    print("sorted-library-manifest-sha256", digest)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"verify_install: {exc}")
