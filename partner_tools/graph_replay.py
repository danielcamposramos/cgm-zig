#!/usr/bin/env python3
"""Generate a portable response file and replay it across compiler versions.

Each parent owns only its immediate children. Every leaf imports a single
common module. Exercise the command line, graph report and executable
separately. A missing edge must fail and changing the common input must
change the answer without changing a parent. This synthetic fixture makes
no claim about time on any other program.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def generate(directory, fanout, depth, jobs):
    require(fanout > 0 and depth > 0 and jobs > 0, "positive dimensions required")
    count = sum(fanout**i for i in range(depth + 1))
    names = ["n%d" % i for i in range(count)]
    names[0] = "probe"
    modules = {}
    args = ["-j%d" % jobs, "-fno-llvm", "-femit-bin=answer"]
    first_leaf = count - fanout**depth
    for i, name in enumerate(names):
        children = names[i * fanout + 1:(i + 1) * fanout + 1] or ["common"]
        modules[name] = children
        for child in children:
            args += ["--dep", child]
        args += [f"-M{name}={name}.zig"]
        terms = [str(i + 1)] + [f'@import("{child}").value' for child in children]
        text = "pub const value: u64 = " + " + ".join(terms) + ";\n"
        if not i:
            text += 'pub fn main() void { @import("std").debug.print("{d}\\n", .{value}); }\n'
        (directory / f"{name}.zig").write_text(text)
    modules["common"] = []
    args.append("-Mcommon=common.zig")
    # Remove exactly one import mapping. Keep every source and module.
    cut = args.index("common")
    require(args[cut - 1] == "--dep", "wrong edge")
    bad = args[:cut - 1] + args[cut + 1:]
    for name, values in (("tree", args), ("missing", bad)):
        (directory / f"{name}.args").write_text("\n".join(values) + "\n")
    return modules, count * (count + 1) // 2, fanout**depth, names[first_leaf]


def validate_graph(graph, modules):
    nodes = graph["modules"]
    table = {n["index"]: n for n in nodes}
    require(len(nodes) == len(table), "duplicate module index")
    wanted = {name + ".zig": name for name in modules}
    # A release can inject target runtime dependencies. Only the graph
    # owner determines their identity. Require both role and index.
    roots = {(r["role"], r["index"]) for r in graph["roots"]
             if r["index"] in table and table[r["index"]]["root_src_path"] not in wanted}
    seen = set()
    count = 0
    for row in table.values():
        name = wanted.get(row["root_src_path"])
        if name is None:
            continue
        require(name not in seen, f"duplicate root {name}")
        seen.add(name)
        edges = [e for e in row["deps"]
                 if (e["import_name"], e["dep_index"]) not in roots]
        require(len(edges) == len(modules[name]), f"edge count at {name}")
        require({e["import_name"] for e in edges} == set(modules[name]), f"wrong dependencies at {name}")
        for edge in edges:
            target = table[edge["dep_index"]]
            require(target["root_src_path"] == edge["import_name"] + ".zig", f"wrong target at {name}")
            count += 1
    require(seen == set(modules), f"resolved {len(seen)}/{len(modules)} fixture modules")
    print(f"graph {len(seen)}/{len(modules)} fixture modules, {count}/{sum(map(len, modules.values()))} edges")


def dimensions(parser):
    parser.add_argument("--fanout", type=int, default=6)
    parser.add_argument("--depth", type=int, default=4)
    parser.add_argument("--jobs", type=int, default=3)


def workspace():
    home = Path(__file__).resolve().parents[1] / "build-graphs"
    home.mkdir(exist_ok=True)
    work = Path(tempfile.mkdtemp(dir=home))
    for key, sub in (("ZIG_GLOBAL_CACHE_DIR", "global"), ("ZIG_LOCAL_CACHE_DIR", "local"), ("TMPDIR", "tmp")):
        (home / sub).mkdir(exist_ok=True)
        os.environ.setdefault(key, str(home / sub))
    return work


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zig", type=Path, required=True)
    dimensions(parser)
    parser.add_argument("--stock", action="store_true", help="Only use flags shared with upstream")
    args = parser.parse_args()
    zig = args.zig.resolve(strict=True)
    work = workspace()
    subprocess.run([zig, "version"], check=True)
    print("receipts", work, flush=True)
    modules, constant, leaves, missing = generate(work, args.fanout, args.depth, args.jobs)
    response = (work / "tree.args").read_bytes()
    print("tree.args", hashlib.sha256(response).hexdigest(), len(modules), "modules", leaves, "leaves")
    common = work / "common.zig"

    def run(label, response, *options):
        start = time.monotonic()
        p = subprocess.run([zig, "build-exe", *options, "@" + response + ".args"],
                           cwd=work, capture_output=True, timeout=600)
        (work / (label + ".log")).write_bytes(p.stdout + p.stderr)
        print(f"{label} exit={p.returncode} wall={time.monotonic() - start:.2f}s", flush=True)
        return p

    def verify(label, value, *options):
        common.write_text(f"pub const value: u64 = {value};\n")
        p = run(label, "tree", *options)
        require(p.returncode == 0, p.stderr[-500:])
        proof = subprocess.run([work / "answer"], cwd=work, capture_output=True, timeout=30)
        want = constant + leaves * value
        require(proof.returncode == 0 and proof.stderr == f"{want}\n".encode(), (proof, want))
        print("result", want)

    verify("initial", 3)
    p = run("cut", "missing")
    require(p.returncode == 1 and b"common" in p.stderr and (missing + ".zig:").encode() in p.stderr,
            f"missing edge not diagnosed at {missing}: {p.stderr[-350:]}")
    verify("changed", 19)
    if args.stock:
        verify("restored", 3)
    else:
        verify("restored", 3, "--analysis-order=layered", "-femit-module-graph=graph.json")
        graph = json.loads((work / "graph.json").read_text())
        validate_graph(graph, modules)
        # Keep the edge name correct and change only its target index.
        first = next(row for row in graph["modules"] if row["root_src_path"] == "probe.zig")
        edge = next(e for e in first["deps"] if e["import_name"] in modules["probe"])
        edge["dep_index"] = first["index"]
        try:
            validate_graph(graph, modules)
        except ValueError as err:
            require(str(err) == "wrong target at probe", str(err))
            print("PASS incorrect target refused")
        else:
            raise ValueError("accepted wrong dependency target")
    require((work / "tree.args").read_bytes() == response, "response file changed")
    print("PASS response replay")


if __name__ == "__main__":
    main()
