"""Negative controls for the const-signature comparator, independent of Zig."""
from contextlib import redirect_stdout
from io import StringIO
import unittest
from unittest.mock import patch

import const_signature_oracle as oracle


class SignatureChecks(unittest.TestCase):
    def result(self, rows):
        self.assertEqual(set(rows), set(oracle.RUNS))
        output = StringIO()
        with patch.object(oracle, "compile_one", side_effect=lambda zig, out, name, **kwargs: rows[name]), \
                patch.object(oracle.sys, "argv", ["probe", "--zig", "unused", "--out", "."]), \
                redirect_stdout(output):
            result = oracle.main()
        return result, output.getvalue()

    def setUp(self):
        self.good = dict(a=(0, {"same"}), b=(0, {"same"}), c_elem=(0, {"other"}),
                         d_len=(0, {"longer"}), a_musl=(0, {"musl"}))

    def test_complete_groups(self):
        self.assertEqual(self.result(self.good)[0], 0)

    def test_missing_one_trace(self):
        for name in self.good:
            with self.subTest(name=name):
                rc, text = self.result({**self.good, name: (0, set())})
                self.assertNotEqual(rc, 0)
                self.assertIn("[UNKNOWN]", text)
                self.assertIn(name, text.split("[UNKNOWN]")[-1])

    def test_wrong_signatures(self):
        for name in ("c_elem", "d_len", "a_musl"):
            with self.subTest(name=name):
                rc, text = self.result({**self.good, name: self.good["a"]})
                self.assertNotEqual(rc, 0)
                self.assertIn("[FAIL]", text)

    def test_compiler_error_overrules_trace(self):
        rc, text = self.result({**self.good, "a": (1, self.good["a"][1])})
        self.assertNotEqual(rc, 0)
        self.assertIn("[FAIL]", text)


if __name__ == "__main__":
    unittest.main()
