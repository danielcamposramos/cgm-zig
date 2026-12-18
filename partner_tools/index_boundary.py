#!/usr/bin/env python3
"""Compare InternPool index, capture and comptime unit round trips.

Supply the extracted Zig 0.17.1 source as --stock and a Zig 0.17.1
compiler as --zig. Run on Linux with libc. This exercises the integer
encoding in debug mode, without creating hundreds of millions of objects.
All scratch inputs, executables and negative logs remain under build-index.
"""
import argparse
import hashlib
import os
from pathlib import Path
import resource
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PROBE = r"""
test "internal index boundary probe" {
    const arg = struct {
        fn get(name: [*:0]const u8) !u32 {
            return std.fmt.parseInt(u32, std.mem.span(std.c.getenv(name) orelse return error.NoArgument), 10);
        }
    }.get;
    const workers = try arg("N_LOCALS");
    const value = try arg("LOCAL_INDEX");
    var pool: InternPool = .empty;
    try pool.init(std.testing.allocator, std.testing.io, workers);
    defer pool.deinit(std.testing.allocator, std.testing.io);
    const tid: Zcu.PerThread.Id = @fromBackingInt(@intCast(workers - 1));
    std.debug.print("locals={d} tid_bits={d} capture_bytes={d} item={d}\n", .{
        pool.locals.len, pool.tid_width, @sizeOf(CaptureValue), value,
    });
    for ([_]Zcu.PerThread.Id{ .main, tid }) |owner| {
        if (try arg("PROBE_UNIT") == 1) {
            const id = (ComptimeUnit.Id.Unwrapped{ .tid = owner, .index = value }).wrap(&pool);
            const raw = AnalUnit.wrap(.{ .@"comptime" = id }).toOptional();
            const decoded = raw.unwrap().?.unwrap().@"comptime".unwrap(&pool);
            std.debug.print("unit owner={d} packed={d} decoded={d}\n", .{
                @backingInt(owner), @backingInt(id), decoded.index,
            });
            try std.testing.expectEqual(owner, decoded.tid);
            try std.testing.expectEqual(value, decoded.index);
            continue;
        }
        const encoded = (Index.Unwrapped{ .tid = owner, .index = value }).wrap(&pool);
        const saved = CaptureValue.wrap(.{ .runtime = encoded });
        const decoded = saved.unwrap().runtime.unwrap(&pool);
        try std.testing.expectEqual(owner, decoded.tid);
        try std.testing.expectEqual(value, decoded.index);
        std.debug.print("roundtrip owner={d} packed={d} decoded={d}\n", .{
            @backingInt(owner), @backingInt(encoded), decoded.index,
        });
    }
}
"""
OPTIONS = """pub const have_llvm = true;
pub const llvm_has_m68k = false;
pub const llvm_has_csky = false;
pub const llvm_has_arc = false;
pub const llvm_has_xtensa = false;
pub const version: [:0]const u8 = "0.17.1+boundary";
pub const semver = @import("std").SemanticVersion.parse(version) catch unreachable;
pub const enable_debug_extensions = true;
pub const enable_logging = true;
pub const enable_link_snapshots = false;
pub const enable_tracy = false;
pub const value_tracing = false;
pub const debug_gpa = false;
pub const dev = .full;
pub const io_mode: enum { threaded, evented } = .threaded;
pub const value_interpret_mode = .direct;
"""

# The number passed to InternPool.init, the local index, expected outcome.
# Two fixtures isolate width from the number of partitions.
CASES = {
    "stock": [(12, 67108863, "ok"), (12, 67108864, "assert"),
              (8, 134217727, "ok"), (8, 134217728, "assert")],
    "fork": [(12, 67108863, "ok"), (12, 67108864, "ok"),
             (12, 134217727, "ok"), (12, 134217728, "refusal"),
             (8, 268435455, "ok"), (8, 268435456, "refusal")],
}


def compile_probe(source, work, zig, options, env):
    dest = work / "src"
    shutil.copytree(source / "src", dest)
    for name, body in [("main.zig", '\ntest { _ = @import("InternPool.zig"); }\n'),
                       ("InternPool.zig", PROBE)]:
        original = (source / "src" / name).read_bytes()
        path = dest / name
        if path.read_bytes() != original:
            raise RuntimeError(f"changed while copying {name}")
        path.write_bytes(original + body.encode())
        print(work.name, name, hashlib.sha256(original).hexdigest(), flush=True)
    exe = work / "probe"
    subprocess.run([zig, "test", "-j2", "-Odebug", "--zig-lib-dir", source / "lib",
                    "-lc", "--dep", "build_options", f"-Mroot={dest / 'main.zig'}",
                    f"-Mbuild_options={options}", "--test-filter", "internal index boundary probe",
                    "--test-no-exec", f"-femit-bin={exe}"], cwd=ROOT, env=env, check=True)
    return exe


def check(exe, env, count, value, outcome, *, unit=False):
    kind = "unit" if unit else "index"
    result = subprocess.run([exe], env=dict(env, N_LOCALS=str(count), LOCAL_INDEX=str(value),
                                            PROBE_UNIT="1" if unit else "0"),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
    log = exe.parent / f"{kind}-{count}-{value}.log"
    log.write_bytes(result.stdout)
    output = result.stdout.decode(errors="replace")
    if outcome == "ok":
        success = result.returncode == 0 and output.count(f"decoded={value}\n") == 2
    elif outcome in ("truncated", "old-mask"):
        decoded = 0 if outcome == "truncated" else value // 2
        success = (result.returncode == 1 and b"TestExpectedEqual" in result.stdout
                   and f"unit owner=0 packed={value} decoded={decoded}\n" in output)
    else:
        expected = {
            "assert": "assert(unwrapped.index <= ip.getIndexMask(u32))" if unit else
                      "assert(unwrapped.index <= ip.getIndexMask(u30))",
            "refusal": "ComptimeUnit.Id: local index" if unit else
                       "InternPool: per-thread Index space exhausted",
        }[outcome]
        success = result.returncode != 0 and expected in output
    if not success or f"item={value}\n" not in output:
        raise RuntimeError(f"expected {outcome} at {count}/{value}, see {log}")
    print(exe.parent.name, kind, count, value, outcome, "PASS", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stock", type=Path, required=True)
    parser.add_argument("--zig", type=Path, required=True)
    args = parser.parse_args()
    root = ROOT / "build-index"
    root.mkdir(exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="probe-", dir=root))
    print("Retained in", work, flush=True)
    options = work / "options.zig"
    options.write_text(OPTIONS)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    env = os.environ.copy()
    env.setdefault("ZIG_GLOBAL_CACHE_DIR", str(root / "global"))
    env.setdefault("ZIG_LOCAL_CACHE_DIR", str(root / "local"))
    env["TMPDIR"] = str(work)
    for name, source in [("stock", args.stock.resolve()), ("fork", ROOT)]:
        exe = compile_probe(source, work / name, args.zig.resolve(), options, env)
        for case in CASES[name]:
            check(exe, env, *case)
        for count in (8, 12):
            top_bit = 1 << (31 - (count - 1).bit_length())
            check(exe, env, count, top_bit - 1, "ok", unit=True)
            check(exe, env, count, top_bit, "truncated" if name == "stock" else "ok", unit=True)
            check(exe, env, count, 2 * top_bit - 1, "old-mask" if name == "stock" else "ok", unit=True)
            check(exe, env, count, 2 * top_bit, "assert" if name == "stock" else "refusal", unit=True)
    print("Verified", sum(map(len, CASES.values())), "index cases and 16 comptime unit cases")


if __name__ == "__main__":
    main()
