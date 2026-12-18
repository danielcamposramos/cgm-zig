"""Checks for the graph measurement procedure. No compiler is needed here."""
from collections import Counter
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import subprocess
import sys

import graph_compare as bench


class GraphComparison(unittest.TestCase):
    def test_positions_and_neighbors(self):
        for n in range(1, 10):
            names = [str(k) for k in range(n)]
            rows = list(bench.orders(names))
            for row in rows:
                self.assertCountEqual(row, names)
            for column in zip(*rows):
                self.assertEqual(Counter(column), Counter(names * (len(rows) // n)))
            counts = Counter((a, b) for row in rows for a, b in zip(row, row[1:]))
            self.assertEqual(len(counts), n * (n - 1))
            self.assertTrue(all(k == len(rows) // n for k in counts.values()))

    def test_controls_do_not_change_graph(self):
        with tempfile.TemporaryDirectory() as root:
            base = Path(root)
            bench.generate(base, 2, 2, 1)
            lines = (base / "tree.args").read_text().splitlines()
            for name in ("tree", "missing"):
                inp = (base / (name + ".args")).read_text().splitlines()
                for mode in ("self", "llvm", "check"):
                    result = bench.response(inp, mode).splitlines()
                    self.assertEqual(result[3:], inp[3:])
                    self.assertEqual(result[0], "-j1")
                    self.assertEqual(result[1], "-fllvm" if mode == "llvm" else "-fno-llvm")
                    self.assertEqual(result[2], "-fno-emit-bin" if mode == "check" else "-femit-bin=answer")
            with self.assertRaisesRegex(ValueError, "driver contract"):
                bench.response(lines + ["-fno-llvm"], "llvm")
            with self.assertRaisesRegex(ValueError, "unknown mode"):
                bench.response(lines, "other")

    def test_missing_compiler_is_not_a_baseline(self):
        for labels in ([], ["one", "one"]):
            with self.assertRaisesRegex(ValueError, "distinct"):
                list(bench.orders(labels))
        with self.assertRaisesRegex(ValueError, "label"):
            bench.tools(["../bin=x"])
        with self.assertRaisesRegex(ValueError, "repeated"):
            bench.tools(["a=" + sys.executable, "b=" + sys.executable])

    def test_units_and_missing_instrument(self):
        linux = "diagnostic\nCGM_TIME 1.28 0.36 123\n"
        mac = "  2.60 real   1.28 user     0.36 sys\n   125952  maximum resident set size\n"
        for system, text in [("linux", linux), ("darwin", mac)]:
            self.assertEqual(bench.measurements(system, text),
                             {"user_s": 1.28, "system_s": 0.36, "peak_bytes": 125952})
            for invalid in ("", text + text, text.replace("123", "0").replace("125952", "0")):
                with self.assertRaises(ValueError):
                    bench.measurements(system, invalid)
        with self.assertRaisesRegex(ValueError, "macOS"):
            bench.clock_command("other")

    def test_program_must_load_and_report_the_result(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root)
            self.assertIsNone(bench.verify_answer(p, "check", 42, p))
            with self.assertRaisesRegex(ValueError, "produce"):
                bench.verify_answer(p, "llvm", 42, p)
            (p / "answer").touch()
            with self.assertRaisesRegex(ValueError, "unexpected"):
                bench.verify_answer(p, "check", 42, p)
            for ret, out, err in [(0, b"", b"43\n"), (1, b"", b"42\n"),
                                  (-6, b"", b"dyld"), (0, b"extra", b"42\n")]:
                result = subprocess.CompletedProcess([], ret, out, err)
                with patch.object(bench.subprocess, "run", return_value=result):
                    with self.assertRaisesRegex(ValueError, "program result"):
                        bench.verify_answer(p, "self", 42, p)
            good = subprocess.CompletedProcess([], 0, b"", b"42\n")
            with patch.object(bench.subprocess, "run", return_value=good):
                self.assertEqual(bench.verify_answer(p, "self", 42, p), 42)

    def test_exclude_incomplete_or_reordered_runs(self):
        schedule = list(bench.orders(["A", "B"]))
        rows = [dict(turn=t, tool=k, wall_s=t, user_s=1.5, system_s=0.5, peak_bytes=t*1024)
                for t, group in enumerate(schedule, 1) for k in group]
        report = bench.summary(rows, schedule)
        self.assertEqual(report["B"]["n"], 2)
        self.assertEqual(report["A"]["wall_s"]["median"], 1.5)
        self.assertEqual(report["A"]["cpu_s"]["median"], 2)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            bench.summary(rows[1:], schedule)
        with self.assertRaisesRegex(ValueError, "order"):
            bench.summary(rows[::-1], schedule)
