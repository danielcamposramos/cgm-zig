#!/usr/bin/env python3
"""Package an already qualified cgm-zig installation on a Linux release host.

The executable digest comes from the native build. The library inventory
comes from the source revision and its install rules. A second pass checks
the compressed stream against both. This program never executes the input.
"""
import argparse
import hashlib
import io
import json
import mmap
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tarfile
from urllib.parse import quote

import verify_install as install


def require(value, detail):
    if not value:
        raise ValueError(detail)


def version_of(script):
    parts = re.findall(
        r"^const zig_version: std\.SemanticVersion = \.\{ \.major = (\d+), \.minor = (\d+), \.patch = (\d+) \};$",
        script, re.M)
    require(len(parts) == 1, "expected one stable Zig version in build.zig")
    return ".".join(parts[0])


def check_linux(tool, header):
    require(header[:6] == b"\x7fELF\x02\x01" and struct.unpack_from("<H", header, 18)[0] == 62,
            "expected a little-endian x86-64 ELF")
    env = dict(os.environ, LC_ALL="C")
    dynamic = subprocess.check_output(["readelf", "-d", tool], env=env)
    segments = subprocess.check_output(["readelf", "-l", tool], env=env)
    require(b"NEEDED" not in dynamic and b"INTERP" not in segments and b"LOAD" in segments,
            "expected a static Linux compiler")


def check_intel_mac(tool, header):
    require(struct.unpack_from("<4I", header) == (0xfeedfacf, 0x1000007, 3, 2),
            "expected an Intel x86-64 Mach-O executable")
    lines = subprocess.check_output(["llvm-objdump-22", "--macho", "--dylibs-used", tool],
                                    text=True).splitlines()[1:]
    require([line.split()[0] for line in lines if line.strip()] == ["/usr/lib/libSystem.B.dylib"],
            "expected only the Apple system library")


TARGETS = {
    "x86_64-linux-musl": ("linux", check_linux,
        "64-bit Linux on x86-64. The compiler includes static musl and LLVM.\n"
        "Native C code may still need system headers and development libraries."),
    "x86_64-macos": ("macos", check_intel_mac,
        "Intel macOS on x86-64. The compiler includes LLVM and links libSystem.\n"
        "The executable is unsigned and has no Apple notarization. Follow your\n"
        "organization's software policy."),
}


def check_executable(path, sha, version, platform, forbidden):
    require(not path.is_symlink() and path.is_file() and path.stat().st_mode & 0o111,
            "expected a regular executable")
    require(install.sha256(path) == sha, "compiler differs from native build")
    with path.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data:
        require(data.find(version.encode()) >= 0, "expected compiler version marker")
        for pattern in forbidden:
            require(pattern and data.find(os.fsencode(pattern)) < 0, "embedded build path")
        TARGETS[platform][1](path, data[:64])


def notices(bootstrap, upstream):
    # These are the dependencies linked by the static bootstrap recipe.
    build = (bootstrap / "build").read_text(encoding="utf-8")
    require(re.findall(r'^ZIG_VERSION="([^"]+)"$', build, re.M) == [upstream],
            "bootstrap version differs from build.zig")
    for name in ("llvm/LICENSE.TXT", "llvm/include/llvm/Support/LICENSE.TXT",
                 "llvm/lib/Support/COPYRIGHT.regex", "llvm/lib/Support/BLAKE3/LICENSE",
                 "clang/LICENSE.TXT", "lld/LICENSE.TXT", "zlib/LICENSE", "zstd/LICENSE"):
        data = (bootstrap / name).read_bytes()
        require(data.strip(), "empty notice " + name)
        yield "licenses/" + name, data
    for name, boundary, credit in (
        ("llvm/lib/Support/xxhash.cpp", b"#include", b"Copyright"),
        ("third-party/siphash/include/siphash/SipHash.h", b"#define", b"Aumasson and Daniel J. Bernstein"),
    ):
        notice, marker, _ = (bootstrap / name).read_bytes().partition(boundary)
        require(marker and credit.lower() in notice.lower(), "missing notice in " + name)
        yield "licenses/" + name + ".notice", notice


def readme(platform, version, revision, sha, lib_hash):
    return f"""cgm-zig {version}
EchoSystems AI Studios

{TARGETS[platform][2]}

Keep bin/zig and lib/zig together. Verify the archive checksum from the
release page before extraction. From this directory run

    shasum -a 256 -c MANIFEST.sha256
    ./bin/zig version
    ./bin/zig env

Use the full path or put the bin directory on PATH. An exported ZIG_LIB_DIR
can override library discovery. Keep reusable caches in your build directory.

The compiler is a safe build with logging and diagnostic extensions.
Its own debug symbols were omitted. Programs can still include debug data.

    https://github.com/danielcamposramos/cgm-zig/releases/tag/{quote(version)}
    https://github.com/danielcamposramos/cgm-zig/tree/{revision}
    https://ziglang.org/documentation/{version.split('+')[0]}/

Compiler sources   {revision}
Executable SHA256  {sha}
Library list hash  {lib_hash}

Zig is by the Zig contributors. The cgm-zig patch set is maintained by
Daniel Campos Ramos and EchoSystems AI Studios with credited human and AI
partners, including GPT 6 Astra on the 0.17.1 port. See PROVENANCE.md in
the release source. The Zig licence is in LICENSE. Additional notices
accompany the bundled components in licenses and lib/zig.
""".encode()


def manifest(digests):
    rows = []
    for name, sha in sorted(digests.items()):
        require(all(p not in ("", ".", "..") for p in name.split("/"))
                and not any(c in name for c in "\r\n\\\0"), "invalid archive member")
        rows.append(f"{sha}  {name}\n")
    return "".join(rows).encode()


def digest_stream(fp):
    digest = hashlib.sha256()
    for chunk in iter(lambda: fp.read(1 << 20), b""):
        digest.update(chunk)
    return digest.hexdigest()


def verify_stream(path, prefix, epoch, expected):
    remaining = dict(expected)
    with tarfile.open(path, "r|xz") as archive:
        for entry in archive:
            name = entry.name.removeprefix(prefix + "/")
            require(name != entry.name and name in remaining and entry.isfile(),
                    "unexpected or duplicate archive member " + entry.name)
            require((entry.uid, entry.gid, entry.mtime, entry.mode) ==
                    (0, 0, epoch, 0o755 if name == "bin/zig" else 0o644),
                    "archive attributes differ " + entry.name)
            with archive.extractfile(entry) as fp:
                require(digest_stream(fp) == remaining.pop(name), "archive bytes differ " + entry.name)
    require(not remaining, f"archive missing {len(remaining)}/{len(expected)} members")


def write_archive(dest, prefix, epoch, files, expected):
    # The working file is retained if qualification fails.
    require(not os.path.lexists(dest), "destination already exists")
    partial = dest.with_name(dest.name + ".partial")
    with partial.open("xb") as sink:
        with subprocess.Popen(["xz", "-6", "-T2", "-c"], stdin=subprocess.PIPE, stdout=sink) as xz:
            with xz.stdin as stream, tarfile.open(fileobj=stream, mode="w|", format=tarfile.GNU_FORMAT) as tar:
                for name, item in sorted(files.items()):
                    info = tarfile.TarInfo(prefix + "/" + name)
                    info.mode = 0o755 if name == "bin/zig" else 0o644
                    info.mtime = epoch
                    if isinstance(item, bytes):
                        info.size = len(item)
                        tar.addfile(info, io.BytesIO(item))
                    else:
                        with item.open("rb") as fp:
                            info.size = os.fstat(fp.fileno()).st_size
                            tar.addfile(info, fp)
        require(xz.returncode == 0, "compression failed")
    subprocess.run(["xz", "--test", partial], check=True)
    verify_stream(partial, prefix, epoch, expected)
    require(not os.path.lexists(dest), "destination appeared during packing")
    partial.rename(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True, help="full commit used to build the compiler")
    parser.add_argument("--prefix", required=True, type=Path, help="qualified installation")
    parser.add_argument("--platform", choices=TARGETS, required=True)
    parser.add_argument("--compiler-sha256", required=True, help="digest recorded on the native host")
    parser.add_argument("--bootstrap", required=True, type=Path, help="verified zig-bootstrap source directory")
    parser.add_argument("--out", required=True, type=Path, help="archive directory, JSON record goes to stdout")
    parser.add_argument("--forbid-path", action="append", default=[], help="additional build path to reject")
    a = parser.parse_args()

    expected, algorithm, _, _ = install.wanted(a.revision)
    upstream = version_of(install.git("show", a.revision + ":build.zig").decode())
    version = upstream + "+cgm." + a.revision[:10]
    epoch = int(install.git("log", "-1", "--format=%ct", a.revision))
    name = f"cgm-zig-{version}-{a.platform}"
    require(not a.prefix.is_symlink() and not any((a.prefix / d).is_symlink() for d in ("bin", "lib")),
            "unexpected symlink in installation")
    tool = a.prefix / "bin/zig"
    check_executable(tool, a.compiler_sha256, version, a.platform,
                     [str(install.ROOT), str(a.prefix.resolve()), *a.forbid_path])
    lib = a.prefix / "lib/zig"
    lib_hash = install.check_library(lib, expected, algorithm)
    files = dict(notices(a.bootstrap, upstream))
    files.update({"lib/zig/" + path: lib / path for path in expected})
    files.update({"bin/zig": tool, "LICENSE": install.git("show", a.revision + ":LICENSE"),
                  "README.txt": readme(a.platform, version, a.revision, a.compiler_sha256, lib_hash)})
    sha = {key: (hashlib.sha256(item).hexdigest() if isinstance(item, bytes) else install.sha256(item))
           for key, item in files.items()}
    require(sha["bin/zig"] == a.compiler_sha256, "compiler changed during packaging")
    lib_entries = {k.removeprefix("lib/zig/"): v for k, v in sha.items() if k.startswith("lib/zig/")}
    require(hashlib.sha256(manifest(lib_entries)).hexdigest() == lib_hash, "library changed during packaging")
    files["MANIFEST.sha256"] = manifest(sha)
    sha["MANIFEST.sha256"] = hashlib.sha256(files["MANIFEST.sha256"]).hexdigest()
    a.out.mkdir(exist_ok=True, parents=True)
    output = a.out / (name + ".tar.xz")
    write_archive(output, name, epoch, files, sha)
    print(json.dumps(dict(name=name, version=version, source_revision=a.revision,
                          os=TARGETS[a.platform][0], platform=a.platform, archive=output.name,
                          bytes=output.stat().st_size, sha256=install.sha256(output),
                          compiler_sha256=a.compiler_sha256, library_manifest_sha256=lib_hash,
                          files=len(files)), indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, tarfile.TarError, subprocess.CalledProcessError, struct.error) as exc:
        sys.exit(f"package_release: {exc}")
