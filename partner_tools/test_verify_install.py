"""Small controls for the release file checks, independent of a compiler."""
import hashlib
from pathlib import Path
import tempfile
import unittest

import verify_install as install


class InstallChecks(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.std = self.root / "lib/zig/std/std.zig"
        for name in ("bin/zig", "lib/zig/std/std.zig", "LICENSE", "README.txt"):
            file = self.root / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(name)
        self.zig = self.root / "bin/zig"
        self.zig.chmod(0o755)
        self.sha = install.sha256(self.zig)
        self.manifest = self.root / "MANIFEST.sha256"
        self.write_manifest()

    def write_manifest(self):
        entries = sorted(install.regular_files(self.root))
        self.manifest.write_text("".join(f"{install.sha256(f)}  {p}\n"
                                         for p, f in entries if f != self.manifest))

    def test_source_blob_and_listing(self):
        expected = {"std/std.zig": hashlib.sha1(b"blob 19\0lib/zig/std/std.zig").hexdigest()}
        row = f"{install.sha256(self.std)}  std/std.zig\n"
        self.assertEqual(install.check_library(self.root / "lib/zig", expected, "sha1"),
                         hashlib.sha256(row.encode()).hexdigest())
        self.std.write_bytes(b"")
        self.write_manifest()
        self.assertEqual(install.check_package(self.root, self.sha), 4)
        with self.assertRaisesRegex(ValueError, "std/std.zig"):
            install.check_library(self.root / "lib/zig", expected, "sha1")

    def test_modified_compiler_even_after_rehash(self):
        self.zig.write_bytes(b"replaced")
        with self.assertRaisesRegex(ValueError, "bin/zig"):
            install.check_package(self.root, self.sha)
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "release record"):
            install.check_package(self.root, self.sha)

    def test_duplicate_row(self):
        self.manifest.write_text(self.manifest.read_text() * 2)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            install.check_package(self.root, self.sha)

    def test_extra_file(self):
        (self.root / "stray").touch()
        with self.assertRaisesRegex(ValueError, "stray"):
            install.check_package(self.root, self.sha)

    def test_missing_file(self):
        self.std.rename(self.std.with_name("moved.zig"))
        with self.assertRaisesRegex(ValueError, "missing lib/zig/std/std.zig"):
            install.check_package(self.root, self.sha)

    def test_linked_directory(self):
        (self.root / "more").symlink_to(self.root / "lib")
        with self.assertRaisesRegex(ValueError, "symlink"):
            install.check_package(self.root, self.sha)

    def test_unrunnable(self):
        self.zig.chmod(0o644)
        with self.assertRaisesRegex(ValueError, "executable"):
            install.check_package(self.root, self.sha)

    def test_rule_requires_a_single_literal_list(self):
        rule = '.blank_extensions = &[_][]const u8{\n // remark\n "test.zig",\n},'
        self.assertEqual(install.suffixes(rule, "blank"), ("test.zig",))
        for bad in ("", rule * 2, rule.replace('"test.zig"', "variable")):
            with self.subTest(rule=bad), self.assertRaises(ValueError):
                install.suffixes(bad, "blank")
