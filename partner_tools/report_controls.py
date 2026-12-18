#!/usr/bin/env python3
"""Exercise file reports and replay a real module graph with the same compiler.

Run from a checkout with python3 partner_tools/report_controls.py --zig /path/to/zig.
Keep each receipt under build-reports. No shared file is used as a test output.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
TIME = "--time-report-json"
LEDGER = "--module-ledger"
GRAPH = "-femit-module-graph"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def run(zig, directory, args, ipc=False):
    # Client Message.exit with no payload. A listening compiler can exit
    # successfully without ever receiving an update request.
    packet = struct.pack("<II", 0, 0) if ipc else b""
    return subprocess.run([zig, *args], cwd=directory, input=packet,
                          capture_output=True, timeout=180)


def flag(option, dest):
    if option.startswith("-f"):
        return [option + "=" + dest]
    return [option, dest]


def negatives(zig, out):
    cases = []
    for option in (LEDGER, TIME, GRAPH):
        cases.append((flag(option, "out") + ["--show-builtin"], (option, "--show-builtin")))
    for option in (LEDGER, TIME):
        cases.extend([
            ([option, "out", "--listen=-"], (option, "--listen")),
            ([option, "", "-fno-emit-bin"], (option, "nonempty")),
            ([option, "out", option, "second"], (option, "more than once")),
        ])
    for first, second in ((TIME, LEDGER), (TIME, GRAPH), (GRAPH, LEDGER),
                          (TIME, "-femit-bin"), (GRAPH, "-femit-bin")):
        cases.append((flag(first, "out") + flag(second, "./out"),
                      (first, "distinct output paths")))
    cases.extend([
        (["--time-report"], ("--time-report", "requires --listen")),
        (["--intern-partitions=2"], ("--intern-partitions=2", "0 allocating lanes")),
    ])
    failures = []
    for i, (args, needles) in enumerate(cases, 1):
        job = out / ("refusal-%02d" % i)
        job.mkdir()
        (job / "probe.zig").write_text("export fn value() u8 { return 5; }\n")
        result = run(zig, job, ["build-obj", "-j2", "-fno-emit-bin", "probe.zig", *args],
                     ipc="--listen=-" in args)
        stderr = result.stderr.decode(errors="replace")
        (job / "stderr").write_text(stderr)
        created = [f for f in ("out", "second") if (job / f).exists()]
        if result.returncode != 1 or created or not all(n in stderr for n in needles):
            failures.append((i, args, result.returncode, created, stderr[-330:]))
    print(f"named refusals {len(cases)-len(failures)}/{len(cases)}")
    for failure in failures:
        print("FAIL", failure)
    return not failures


def check_values(timing, ledger):
    require(timing["schema"] == "cgm-zig.time-report.v1", "time schema")
    require(ledger["schema"] == "cgm-zig.module-ledger.v1", "ledger schema")
    rows = ledger["modules"]
    require(rows and timing["decls_len"] > 0, "empty measurements")
    require(all(r["decls_total"] == r["context_free"] + r["context_sensitive"]
                and r["analyses"] >= r["decls_total"] for r in rows), "lost analyses")
    total = sum(r["decls_total"] for r in rows) + ledger["unattributed_decls"]
    require(total == timing["decls_len"], "ledger and time report disagree")
    heavy, = [r for r in rows if r["name"] == "heavy"]
    root, = [r for r in rows if r["name"] == "root"]
    require(heavy["context_free"] and heavy["context_sensitive"], "generic split")
    require(heavy["analyses"] > root["analyses"], "no attribution to heavy")
    return total

def positives(zig, out):
    job = out / "combined"
    shutil.copytree(ROOT / "partner_tools/fixtures/module_ledger", job)
    result = run(zig, job, ["build-exe", "-j2", "-fno-emit-bin", "--analysis-order=layered",
                            TIME, "time.json", LEDGER, "ledger.json", GRAPH + "=graph.json",
                            "--dep", "heavy", "-Mroot=root.zig", "-Mheavy=heavy.zig"])
    require(result.returncode == 0, result.stderr[-500:])
    require(b"analysis order layered" in result.stderr, "ranking request missing")
    timing, ledger, graph = [json.loads((job / (k + ".json")).read_text())
                              for k in ("time", "ledger", "graph")]
    total = check_values(timing, ledger)
    rows = graph["modules"]
    modules = {r["index"]: r for r in rows}
    require(len(modules) == len(rows), "duplicate module index")
    root, = [r for r in rows if r["root_src_path"] == "root.zig"]
    edge, = [e for e in root["deps"] if e["import_name"] == "heavy"]
    require(modules[edge["dep_index"]]["root_src_path"] == "heavy.zig", "wrong module edge")
    args = ["ast-check", "--module-graph=graph.json", "--as-module=" + str(root["index"]),
            "--check-decls", "--json", "root.zig"]
    check = run(zig, job, args)
    require(check.returncode == 0, check.stderr[-500:])
    proof = json.loads(check.stdout)
    record, = proof["files"]
    require(proof["summary"]["checked"] == 1 and record["status"] == "ok", "skipped root")
    require(record["check_semantics"] == "strict" and
            record["as_module_name"] == root["fully_qualified_name"], "wrong scope")
    require(record["decl_stats"]["arity_matched"] > 0, "no call checked")
    print(f"graph replay: {len(rows)} modules, {total} declarations accounted for")
    # Prove that strict checking consults the generated graph. Keep the
    # original intact, changing only the import name on a scratch copy.
    edge["import_name"] += "_removed"
    (job / "bad.json").write_text(json.dumps(graph))
    args[1] = "--module-graph=bad.json"
    broken = run(zig, job, args)
    require(broken.returncode == 1, "broken graph silently accepted")
    failure = json.loads(broken.stdout)
    require(failure["summary"]["failed"] == 1 and
            "heavy" in json.dumps(failure["files"][0]["errors"]), "wrong refusal")
    print("graph with missing dependency refused by name")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--zig", required=True, type=Path)
    args = parser.parse_args()
    zig = args.zig.resolve(strict=True)
    base = ROOT / "build-reports"
    base.mkdir(exist_ok=True)
    for var, sub in (("ZIG_GLOBAL_CACHE_DIR", "global"), ("ZIG_LOCAL_CACHE_DIR", "local"),
                     ("TMPDIR", "tmp")):
        (base / sub).mkdir(exist_ok=True)
        os.environ.setdefault(var, str(base / sub))
    out = Path(tempfile.mkdtemp(dir=base))
    print("receipts", out)
    subprocess.run([zig, "version"], check=True)
    ok = negatives(zig, out)
    positives(zig, out)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
