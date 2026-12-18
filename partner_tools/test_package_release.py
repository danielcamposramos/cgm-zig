"""Release construction and independent stream checks on a tiny artificial payload."""
import hashlib
import io
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import package_release as pack


class ArchiveChecks(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.base = Path(scratch.name)
        self.out = self.base / "sample.tar.xz"
        self.exe = self.base / "tool"
        self.exe.write_bytes(b"compiler version")
        self.exe.chmod(0o755)
        self.files = {"lib/zig/std/std.zig": b"std", "bin/zig": self.exe}
        self.expect = {k: hashlib.sha256(v if isinstance(v, bytes) else v.read_bytes()).hexdigest()
                       for k, v in self.files.items()}

    def test_repacking_is_invariant_to_paths_times_modes_and_order(self):
        pack.write_archive(self.out, "sample", 100, self.files, self.expect)
        clone = self.base / "other"
        clone.write_bytes(self.exe.read_bytes())
        clone.chmod(0o700)
        other = self.base / "other.tar.xz"
        pack.write_archive(other, "sample", 100, dict(reversed({**self.files, "bin/zig": clone}.items())),
                           self.expect)
        self.assertEqual(self.out.read_bytes(), other.read_bytes())

    def test_no_overwrite(self):
        self.out.write_bytes(b"previous")
        with self.assertRaisesRegex(ValueError, "already exists"):
            pack.write_archive(self.out, "sample", 100, self.files, self.expect)
        self.assertEqual(self.out.read_bytes(), b"previous")

    def test_renamed_or_changed_input_cannot_be_released(self):
        self.exe.write_bytes(b"second version")
        with self.assertRaisesRegex(ValueError, "bytes differ"):
            pack.write_archive(self.out, "sample", 100, self.files, self.expect)
        self.assertFalse(self.out.exists())

    def test_archive_cannot_silently_omit_files(self):
        with self.assertRaisesRegex(ValueError, "missing 1/2"):
            pack.write_archive(self.out, "sample", 100, {"bin/zig": self.exe}, self.expect)
        self.assertFalse(self.out.exists())

    def test_invalid_member_spelling(self):
        for name in ("../wrong", "/full", "a//b", "lib/../bin/zig", "line\nbreak", "dir\\file", "a\0"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "invalid archive"):
                pack.manifest({name: "a" * 64})

    def test_duplicate_member(self):
        with tarfile.open(self.out, "w:xz") as tar:
            for _ in range(2):
                info = tarfile.TarInfo("sample/lib/zig/std/std.zig")
                info.size = 3
                info.mtime = 100
                tar.addfile(info, io.BytesIO(b"std"))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            pack.verify_stream(self.out, "sample", 100, self.expect)

    def test_native_identity_is_a_separate_input(self):
        for sha, version, block, message in (
                ("a" * 64, "version", [], "differs from native"),
                (self.expect["bin/zig"], "other", [], "version marker"),
                (self.expect["bin/zig"], "version", ["compiler"], "embedded build path")):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                pack.check_executable(self.exe, sha, version, "x86_64-linux-musl", block)

    def test_dynamic_dependency_is_rejected(self):
        header = b"\x7fELF\x02\x01" + b"\0" * 12 + b"\x3e\0"
        for dynamic, phdr in ((b"NEEDED", b"LOAD"), (b"", b"INTERP LOAD")):
            with patch.object(pack.subprocess, "check_output", side_effect=[dynamic, phdr]):
                with self.assertRaisesRegex(ValueError, "static Linux"):
                    pack.check_linux(self.exe, header)

    def test_extra_mach_dependency_is_rejected(self):
        header = pack.struct.pack("<4I", 0xfeedfacf, 0x1000007, 3, 2)
        deps = "zig:\n\t/usr/lib/libSystem.B.dylib (version)\n"
        with patch.object(pack.subprocess, "check_output", return_value=deps):
            pack.check_intel_mac(self.exe, header)
        with patch.object(pack.subprocess, "check_output", return_value=deps + "\t/external/libLLVM.dylib\n"):
            with self.assertRaisesRegex(ValueError, "Apple system"):
                pack.check_intel_mac(self.exe, header)

    def test_upstream_version_owned_by_source(self):
        s = "const zig_version: std.SemanticVersion = .{ .major = 1, .minor = 23, .patch = 4 };\n"
        self.assertEqual(pack.version_of(s), "1.23.4")
        for ambiguous in ("", s + s):
            with self.assertRaisesRegex(ValueError, "one stable"):
                pack.version_of(ambiguous)
        (self.base / "build").write_text('ZIG_VERSION="1.23.5"\n')
        with self.assertRaisesRegex(ValueError, "bootstrap version"):
            list(pack.notices(self.base, "1.23.4"))


if __name__ == "__main__":
    unittest.main()
