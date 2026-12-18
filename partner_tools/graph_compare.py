#!/usr/bin/env python3
"""Compare compilers on one generated graph on Linux or macOS.

Supply --zig LABEL=PATH for each compiler. Use --mode check for a build
without binary output, llvm for an LLVM executable or self for the x86-64
self-hosted executable. Each round gives all compilers the same new input.
Only a successful check or a program with the expected result counts.
The reported times exclude generation, controls and execution.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import statistics
import subprocess
import sys
import time

from graph_replay import dimensions, generate, require, workspace


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1048576), b""):
            h.update(block)
    return h.hexdigest()


def orders(labels):
    """Balance positions and preceding compilers, with no factorial expansion."""
    n = len(labels)
    require(n > 0 and len(set(labels)) == n, "expected distinct compiler labels")
    row = [0]
    while len(row) < n:
        i = len(row)
        row.append((i + 1) // 2 if i % 2 else n - i // 2)
    for offset in range(n):
        rotated = [labels[(i + offset) % n] for i in row]
        yield rotated
        if n > 1 and n % 2:
            yield rotated[::-1]


def response(lines, mode):
    require(lines.count("-fno-llvm") == lines.count("-femit-bin=answer") == 1,
            "changed graph driver contract")
    args = lines.copy()
    if mode == "check":
        args[args.index("-femit-bin=answer")] = "-fno-emit-bin"
    elif mode == "llvm":
        args[args.index("-fno-llvm")] = "-fllvm"
    else:
        require(mode == "self", "unknown mode")
    return "\n".join(args) + "\n"


def clock_command(host):
    if host == "darwin":
        return ["/usr/bin/time", "-l"]
    require(host == "linux", "need macOS time or GNU time on Linux")
    return ["/usr/bin/time", "-f", "\nCGM_TIME %U %S %M"]


def measurements(host, text):
    if host == "darwin":
        cpu = re.findall(r"^\s*[\d.]+ real\s+([\d.]+) user\s+([\d.]+) sys\s*$", text, re.M)
        rss = re.findall(r"^\s*(\d+)\s+maximum resident set size\s*$", text, re.M)
        require(len(cpu) == len(rss) == 1, "incomplete or duplicate time -l record")
        user, system = cpu[0]
        size = int(rss[0])
    else:
        require(host == "linux", "unsupported clock")
        obs = re.findall(r"^CGM_TIME ([\d.]+) ([\d.]+) (\d+)$", text, re.M)
        require(len(obs) == 1, "incomplete or duplicate GNU time record")
        user, system, kib = obs[0]
        size = int(kib) * 1024
    require(size > 0, "missing resident size")
    return dict(user_s=float(user), system_s=float(system), peak_bytes=size)


def tools(values):
    paths, detail = {}, {}
    for entry in values:
        key, sep, raw = entry.partition("=")
        require(sep and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", key) and
                key.casefold() not in {k.casefold() for k in paths},
                "use a unique label followed by = and a compiler path")
        compiler = Path(raw).resolve(strict=True)
        require(compiler.is_file() and all(not compiler.samefile(p) for p in paths.values()),
                "missing or repeated compiler")
        paths[key] = compiler
    for key, compiler in paths.items():
        v = subprocess.check_output([compiler, "version"], text=True, timeout=30).strip()
        require(v and len(v.splitlines()) == 1, "unknown compiler version")
        detail[key] = dict(version=v, sha256=digest(compiler))
    return paths, detail


def verify_answer(work, mode, expected, receipt):
    exe = work / "answer"
    if mode == "check":
        require(not exe.exists(), "unexpected program from a compile-only check")
        return None
    require(exe.is_file(), "compiler did not produce the expected executable")
    run = subprocess.run([exe], cwd=work, capture_output=True, timeout=30)
    (receipt / "stdout").write_bytes(run.stdout)
    (receipt / "stderr").write_bytes(run.stderr)
    require(run.returncode == 0 and run.stderr == f"{expected}\n".encode() and not run.stdout,
            ("program result", run.returncode, run.stdout[:80], run.stderr[:200]))
    return expected


def retain_artifacts(work, dest):
    for item in work.glob("answer*"):
        item.rename(dest / item.name)


def summary(rows, order):
    def stats(items):
        return dict(min=min(items), median=statistics.median(items), max=max(items))

    result = {}
    require(len(rows) == sum(map(len, order)), "incomplete measurements")
    for turn, run in enumerate(order, 1):
        require([r["tool"] for r in rows if r["turn"] == turn] == run, "wrong compiler order")
    for key in order[0]:
        obs = [r for r in rows if r["tool"] == key]
        result[key] = dict(n=len(obs), wall_s=stats([r["wall_s"] for r in obs]),
                           cpu_s=stats([r["user_s"] + r["system_s"] for r in obs]),
                           peak_bytes=stats([r["peak_bytes"] for r in obs]))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zig", action="append", required=True, metavar="LABEL=PATH")
    parser.add_argument("--mode", choices=["check", "llvm", "self"], required=True)
    parser.add_argument("--cycles", type=int, default=1)
    dimensions(parser)
    args = parser.parse_args()
    require(args.cycles > 0, "positive cycle count required")
    timer = clock_command(sys.platform)
    work = workspace()
    print("receipts", work, flush=True)
    paths, detail = tools(args.zig)
    labels = list(paths)
    order = list(orders(labels)) * args.cycles
    nodes, constant, leaves, missing = generate(work, args.fanout, args.depth, args.jobs)
    for name in ("tree", "missing"):
        src = work / (name + ".args")
        (work / (name + ".bench")).write_text(response(src.read_text().splitlines(), args.mode))
    graph = work / "tree.bench"
    header = dict(mode=args.mode, jobs=args.jobs, depth=args.depth, fanout=args.fanout,
                  host=sys.platform, arch=platform.machine(), cpus=os.cpu_count(), tools=detail,
                  modules=len(nodes), edges=sum(map(len, nodes.values())), leaves=leaves,
                  response_sha256=digest(graph), base_sha256=digest(work / "tree.args"),
                  order=order, warmup=labels)
    common = work / "common.zig"
    common.write_text("pub const value: u64 = 3;\n")
    env = dict(os.environ, LC_ALL="C")
    for key, compiler in paths.items():
        folder = work / ("control-" + key)
        folder.mkdir()
        check = subprocess.run([compiler, "build-exe", "@missing.bench"], cwd=work, env=env,
                               capture_output=True, timeout=600)
        (folder / "compile.log").write_bytes(check.stdout + check.stderr)
        require(check.returncode == 1 and b"common" in check.stderr and
                (missing + ".zig:").encode() in check.stderr, "invalid missing edge diagnostic " + key)
        retain_artifacts(work, folder)
    print("missing edge", f"{len(paths)}/{len(paths)}", flush=True)
    rows = []
    for turn, sequence in enumerate([labels, *order]):
        value = 3 + 16 * turn
        text = f"pub const value: u64 = {value};\n"
        common.write_text(text)
        for position, key in enumerate(sequence):
            folder = work / f"{turn}-{key}"
            folder.mkdir()
            require(not (work / "answer").exists(), "stale executable")
            load = os.getloadavg()[0]
            t0 = time.monotonic_ns()
            p = subprocess.run([*timer, paths[key], "build-exe", "@tree.bench"],
                               cwd=work, env=env, capture_output=True, timeout=600)
            elapsed = (time.monotonic_ns() - t0) / 1e9
            (folder / "compile.log").write_bytes(p.stdout + p.stderr)
            require(p.returncode == 0, (key, p.returncode, p.stderr[:400]))
            row = measurements(sys.platform, p.stderr.decode(errors="replace"))
            result = verify_answer(work, args.mode, constant + value * leaves, folder)
            retain_artifacts(work, folder)
            require(common.read_text() == text and digest(graph) == header["response_sha256"],
                    "changed source or arguments")
            row.update(turn=turn, position=position, tool=key, wall_s=elapsed,
                       load1=load, input=value, output=result)
            with (work / "runs.jsonl").open("a") as out:
                print(json.dumps(row), file=out)
            rows.append(row)
            print(f"{turn}/{len(order)} {key} {elapsed:.3f} s {row['peak_bytes']} bytes", flush=True)
    for key, path in paths.items():
        require(digest(path) == detail[key]["sha256"], "compiler changed during measurement")
    by_tool = summary(rows[len(labels):], order)
    result = dict(**header, runs=rows, summary=by_tool)
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    for key, item in by_tool.items():
        print(key, f"{item['n']}/{len(order)}", json.dumps(item))


if __name__ == "__main__":
    main()
