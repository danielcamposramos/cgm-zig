//! File reports consume one completed compiler update. Each enables collection
//! of its input data. IPC owns a separate stream and returns before this writer.
const ReportFiles = @This();

const std = @import("std");
const Io = std.Io;
const fatal = std.process.fatal;
const Compilation = @import("Compilation.zig");
const ModuleLedger = @import("ModuleLedger.zig");

test {
    _ = ModuleLedger;
}

pub const Kind = enum { @"--time-report-json", @"--module-ledger" };
paths: std.enums.EnumMap(Kind, []const u8) = .empty,

pub fn add(self: *ReportFiles, kind: Kind, path: []const u8) void {
    if (path.len == 0) fatal("{s} requires a nonempty path", .{@tagName(kind)});
    if (self.paths.contains(kind)) fatal("{s} was requested more than once", .{@tagName(kind)});
    self.paths.put(kind, path);
}

pub fn requested(self: *const ReportFiles) bool {
    return self.paths.count() != 0;
}

pub fn checkMode(self: *ReportFiles, early_exit: ?[]const u8, listening: bool) void {
    var it = self.paths.iterator();
    const first = it.next() orelse return;
    const mode = early_exit orelse if (listening) "--listen" else return;
    fatal("{s} cannot be combined with {s}: the file needs a single completed compiler update", .{ @tagName(first.key), mode });
}

/// Compare destinations before Compilation.create can touch them. Use the
/// declared Emit fields so a new output participates automatically. This
/// detects lexical aliases such as x and ./x before either path exists.
pub fn checkPaths(self: *ReportFiles, arena: std.mem.Allocator, cwd: []const u8, options: *const Compilation.CreateOptions) !void {
    if (!self.requested() and options.emit_module_graph != .yes_path) return;
    var claimed: std.StringHashMapUnmanaged([]const u8) = .empty;
    defer claimed.deinit(arena);
    var it = self.paths.iterator();
    while (it.next()) |entry| try claim(&claimed, arena, cwd, @tagName(entry.key), entry.value.*);
    if (options.emit_module_graph == .yes_path)
        try claim(&claimed, arena, cwd, "-femit-module-graph", options.emit_module_graph.yes_path);
    inline for (@typeInfo(Compilation.CreateOptions).@"struct".field_names) |name| {
        if (@TypeOf(@field(options, name)) == Compilation.CreateOptions.Emit and !std.mem.eql(u8, name, "emit_module_graph")) {
            const emit = @field(options, name);
            if (emit == .yes_path) {
                const absolute = try std.fs.path.resolveAlloc(arena, &.{ cwd, emit.yes_path });
                if (claimed.get(absolute)) |other| conflict(other, name, absolute);
            }
        }
    }
}

fn claim(paths: *std.StringHashMapUnmanaged([]const u8), arena: std.mem.Allocator, cwd: []const u8, name: []const u8, path: []const u8) !void {
    const absolute = try std.fs.path.resolveAlloc(arena, &.{ cwd, path });
    const dest = try paths.getOrPut(arena, absolute);
    if (dest.found_existing) conflict(dest.value_ptr.*, name, absolute);
    dest.value_ptr.* = name;
}

fn conflict(first: []const u8, second: []const u8, path: []const u8) noreturn {
    fatal("{s} and {s} require distinct output paths, both resolve to {s}", .{ first, second, path });
}

pub fn write(self: *ReportFiles, comp: *Compilation, io: Io) !void {
    var it = self.paths.iterator();
    while (it.next()) |entry| switch (entry.key) {
        .@"--time-report-json" => try writeTimeReportJson(comp, io, entry.value.*),
        .@"--module-ledger" => try writeModuleLedgerJson(comp, io, entry.value.*),
    };
}

/// The v1 wire format exports IPC summary counters. Per-declaration data
/// and the LLVM pass payload are represented by their lengths.
fn writeTimeReportJson(comp: *Compilation, io: Io, json_path: []const u8) !void {
    const tr = if (comp.time_report) |*t| t else fatal("--time-report-json requires timing data for this compilation", .{});
    const s = tr.stats;

    var file = try Io.Dir.cwd().createFile(io, json_path, .{});
    defer file.close(io);
    var buffer: [4096]u8 = undefined;
    var file_writer = file.writer(io, &buffer);
    const w = &file_writer.interface;

    try w.print(
        \\{{
        \\  "schema": "cgm-zig.time-report.v1",
        \\  "n_reachable_files": {d},
        \\  "n_imported_files": {d},
        \\  "n_generic_instances": {d},
        \\  "n_inline_calls": {d},
        \\  "cpu_ns_parse": {d},
        \\  "cpu_ns_astgen": {d},
        \\  "cpu_ns_sema": {d},
        \\  "cpu_ns_codegen": {d},
        \\  "cpu_ns_link": {d},
        \\  "real_ns_files": {d},
        \\  "real_ns_decls": {d},
        \\  "real_ns_llvm_emit": {d},
        \\  "real_ns_link_flush": {d},
        \\  "llvm_pass_timings_len": {d},
        \\  "decls_len": {d},
        \\  "use_llvm": {}
        \\}}
        \\
    , .{
        s.n_reachable_files,
        s.n_imported_files,
        s.n_generic_instances,
        s.n_inline_calls,
        s.cpu_ns_parse,
        s.cpu_ns_astgen,
        s.cpu_ns_sema,
        s.cpu_ns_codegen,
        s.cpu_ns_link,
        s.real_ns_files,
        s.real_ns_decls,
        s.real_ns_llvm_emit,
        s.real_ns_link_flush,
        tr.llvm_pass_timings.len,
        tr.decl_sema_info.count(),
        comp.zcu != null and comp.zcu.?.llvm_object != null,
    });
    try file_writer.end();
}

fn writeModuleLedgerJson(comp: *Compilation, io: Io, json_path: []const u8) !void {
    var ledger = ModuleLedger.collect(comp.gpa, comp) catch |err| switch (err) {
        error.NoTimeReport => fatal("--module-ledger needs the timing data for a Zig compilation unit, which is unavailable", .{}),
        error.OutOfMemory => |e| return e,
    };
    defer ledger.deinit(comp.gpa);

    var file = try Io.Dir.cwd().createFile(io, json_path, .{});
    defer file.close(io);
    var buffer: [4096]u8 = undefined;
    var file_writer = file.writer(io, &buffer);
    try ModuleLedger.writeJson(ledger, &file_writer.interface);
    try file_writer.end();
}
