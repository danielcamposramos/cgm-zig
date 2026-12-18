//! Renders the fork's own sources into two projections, and mirrors everything
//! else, so the output is a COMPLETE, self-sufficient tree the compiler can be
//! pointed at. That completeness is not cosmetic: `lib/` is a whole sysroot --
//! 13k C headers, libunwind and libcxx sources, `.def` files -- and `src/`
//! `@import`s `.zon` data files. A Zig-only projection is missing all of it and
//! the compiler fails with `FileNotFound`, which is exactly how this was found.
//!
//!
//!   MR ("machine readable") -- the code with every comment removed. This is
//!       what the compiler compiles FROM. It is byte-for-byte equivalent to the
//!       source as far as the tokenizer is concerned, which is the property the
//!       `--verify` control proves rather than assumes.
//!   HR ("human readable") -- the comments only, in source order, each block
//!       carrying the source line it starts on, so a reader can address any
//!       comment by `file:line` of the ORIGINAL file. Never enters a compile.
//!
//! The renderer is TOKEN-AWARE, and it has to be. A line-prefix or regex
//! stripper corrupts two constructs that occur throughout this tree:
//!
//!   * multiline string lines -- `\\ // not a comment` is STRING CONTENT and a
//!     `//`-stripper would silently truncate it;
//!   * string literals containing `//`, e.g. `"https://ziglang.org"`.
//!
//! Both are tokens here and are copied byte-exact. What is dropped is exactly:
//! `doc_comment` and `container_doc_comment` TOKENS (`///` and `//!`), and the
//! plain `//` comment runs that the tokenizer skips BETWEEN tokens and which
//! therefore never appear as tokens at all. Note that `////` is a plain comment,
//! not a doc comment -- `tokenizer.zig`'s `doc_comment_start` state falls back to
//! `line_comment` on a third slash -- and this renderer inherits that
//! classification by construction instead of restating it.
//!
//! Line modes (see `--mode`), both measured before either was recommended:
//!   keep    -- remove comment BYTES, keep every newline. Line numbers in every
//!              compiler diagnostic then map 1:1 onto the commented file, so no
//!              line map is needed anywhere.
//!   compact -- also remove lines that BECAME blank. A line that was already
//!              blank in the source is preserved: that is the author's spacing,
//!              not an artifact of comment removal.

const std = @import("std");
const Io = std.Io;
const Allocator = std.mem.Allocator;
const Tokenizer = std.zig.Tokenizer;
const Sha256 = std.crypto.hash.sha2.Sha256;
/// The line-map format has ONE declaration, in the compiler's own module. The
/// renderer writes maps through it and `Zcu` reads them through it, so the two
/// sides cannot drift apart.
const LineMap = @import("LineMap");

/// Bumped whenever rendering output could change for unchanged input. It is a
/// manifest field so a stale tree re-renders instead of being trusted.
pub const renderer_version = "1";

const Mode = enum { keep, compact };

const usage =
    \\usage: machine_tree --out <dir> --mode keep|compact [options]
    \\
    \\  --root <dir>     source root (default ".")
    \\  --out <dir>      destination root; <out>/src/... <out>/lib/... <out>/hr/...
    \\  --mode <mode>    keep | compact   (REQUIRED -- never defaulted)
    \\  --dir <name>     subtree to render, repeatable (default: src, lib)
    \\  --verify         token-stream identity check per file (control P1)
    \\  --check          verify the EXISTING rendered tree against the source and
    \\                   write NOTHING. Names the first mismatching token per file.
    \\  --quiet          suppress the summary
    \\  --tokenize-only  walk and tokenize only; write nothing. The instrument for
    \\                   comparing a tokenizer pass over the commented tree with one
    \\                   over the MR tree.
    \\
;

fn fatal(comptime fmt: []const u8, args: anytype) noreturn {
    std.debug.print("machine_tree: " ++ fmt ++ "\n", args);
    std.process.exit(2);
}

// ---------------------------------------------------------------- rendering

const Comment = struct { line: usize, text: []const u8 };

const Rendered = struct {
    mr: [:0]u8,
    comments: []Comment,
    /// keep mode: always 0. compact mode: lines dropped because they became blank.
    lines_dropped: usize,
    /// compact mode only: `map[i]` is the 1-based SOURCE line of rendered line
    /// i+1. Empty in keep mode, where the mapping is the identity by
    /// construction. Built by the same pass that drops the lines -- never
    /// re-derived afterwards by diffing, which could disagree with what was
    /// actually written.
    map: []u32,
};

/// A byte between two tokens that is neither whitespace nor the start of a
/// comment. The tokenizer's own grammar says this cannot happen -- anything else
/// becomes a token, including `invalid`. If it ever does happen, this renderer
/// REFUSES BY NAME rather than dropping bytes it does not understand.
const RenderError = error{UnexpectedByteBetweenTokens} || Allocator.Error;

fn render(gpa: Allocator, src: [:0]const u8, mode: Mode) RenderError!Rendered {
    var mr: std.ArrayList(u8) = .empty;
    errdefer mr.deinit(gpa);
    var comments: std.ArrayList(Comment) = .empty;
    errdefer comments.deinit(gpa);

    var pos: usize = 0;
    var line: usize = 1;

    // `Tokenizer.init` skips a UTF-8 BOM, so the first token starts past it and
    // the BOM would land in the leading gap. Copy it through explicitly; it is
    // not whitespace and the gap walker would (correctly) refuse it.
    if (std.mem.startsWith(u8, src, "\xEF\xBB\xBF")) {
        try mr.appendSlice(gpa, src[0..3]);
        pos = 3;
    }

    var tk: Tokenizer = .init(src);
    while (true) {
        const t = tk.next();
        try emitGap(gpa, &mr, &comments, src[pos..t.loc.start], &line);
        if (t.tag == .eof) break;
        const text = src[t.loc.start..t.loc.end];
        switch (t.tag) {
            .doc_comment, .container_doc_comment => {
                // A TOKEN, so it never reaches the gap walker. Its bytes stop
                // before the newline, which stays in the following gap and is
                // therefore preserved in keep mode without special handling.
                try comments.append(gpa, .{ .line = line, .text = text });
            },
            else => try mr.appendSlice(gpa, text),
        }
        line += std.mem.count(u8, text, "\n");
        pos = t.loc.end;
    }

    var dropped: usize = 0;
    if (mode == .compact) {
        var map: std.ArrayList(u32) = .empty;
        errdefer map.deinit(gpa);
        const compacted = try compact(gpa, src, mr.items, &dropped, &map);
        mr.deinit(gpa);
        return .{
            .mr = compacted,
            .comments = try comments.toOwnedSlice(gpa),
            .lines_dropped = dropped,
            .map = try map.toOwnedSlice(gpa),
        };
    }
    return .{
        .mr = try mr.toOwnedSliceSentinel(gpa, 0),
        .comments = try comments.toOwnedSlice(gpa),
        .lines_dropped = 0,
        .map = &.{},
    };
}

fn emitGap(
    gpa: Allocator,
    mr: *std.ArrayList(u8),
    comments: *std.ArrayList(Comment),
    gap: []const u8,
    line: *usize,
) RenderError!void {
    var i: usize = 0;
    while (i < gap.len) {
        const c = gap[i];
        if (c == '/' and i + 1 < gap.len and gap[i + 1] == '/') {
            var j = i;
            while (j < gap.len and gap[j] != '\n') j += 1;
            try comments.append(gpa, .{ .line = line.*, .text = gap[i..j] });
            i = j; // the newline itself is whitespace and is copied below
            continue;
        }
        if (c == '\n') line.* += 1;
        if (c == ' ' or c == '\t' or c == '\n' or c == '\r') {
            try mr.append(gpa, c);
            i += 1;
            continue;
        }
        return error.UnexpectedByteBetweenTokens;
    }
}

fn isBlank(s: []const u8) bool {
    for (s) |c| if (c != ' ' and c != '\t' and c != '\r') return false;
    return true;
}

/// Drop only the lines that comment removal EMPTIED. A line blank in the source
/// stays blank in the output: that spacing is authored, and deleting it would
/// make `compact` a reformatter rather than a comment stripper.
fn compact(
    gpa: Allocator,
    src: []const u8,
    keep_bytes: []const u8,
    dropped: *usize,
    map: *std.ArrayList(u32),
) Allocator.Error![:0]u8 {
    var out: std.ArrayList(u8) = .empty;
    errdefer out.deinit(gpa);

    var src_it = std.mem.splitScalar(u8, src, '\n');
    var keep_it = std.mem.splitScalar(u8, keep_bytes, '\n');
    var first = true;
    var src_line: u32 = 0;
    while (keep_it.next()) |kl| {
        const sl = src_it.next() orelse "";
        src_line += 1;
        if (isBlank(kl) and !isBlank(sl)) {
            dropped.* += 1;
            continue;
        }
        if (!first) try out.append(gpa, '\n');
        first = false;
        try out.appendSlice(gpa, kl);
        // This line survives, and it is the next rendered line. Recording the
        // pairing HERE -- inside the loop that decides it -- is what makes the
        // map exact rather than a reconstruction.
        try map.append(gpa, src_line);
    }
    return out.toOwnedSliceSentinel(gpa, 0);
}

// ------------------------------------------------------- the P1 control

const Mismatch = struct {
    index: usize,
    src_tag: []const u8,
    mr_tag: []const u8,
    src_text: []const u8,
    mr_text: []const u8,
};

/// The load-bearing control: the token stream of the SOURCE with doc-comment
/// tokens removed must equal the token stream of the MR, tag and bytes, in
/// order. If this holds for a file, the renderer changed nothing the compiler
/// can see in that file. Returns the first mismatch, or null.
fn verifyTokens(src: [:0]const u8, mr: [:0]const u8) ?Mismatch {
    var a: Tokenizer = .init(src);
    var b: Tokenizer = .init(mr);
    var n: usize = 0;
    while (true) : (n += 1) {
        var ta = a.next();
        while (ta.tag == .doc_comment or ta.tag == .container_doc_comment) ta = a.next();
        const tb = b.next();
        const sa = src[ta.loc.start..ta.loc.end];
        const sb = mr[tb.loc.start..tb.loc.end];
        if (ta.tag != tb.tag or !std.mem.eql(u8, sa, sb)) return .{
            .index = n,
            .src_tag = @tagName(ta.tag),
            .mr_tag = @tagName(tb.tag),
            .src_text = sa,
            .mr_text = sb,
        };
        if (ta.tag == .eof) return null;
    }
}

const LineMismatch = struct {
    rendered_line: u32,
    source_line: u32,
    why: []const u8,
};

/// Line slices, indexed once per file. The first version of this walked the
/// text from the start for every line, which is O(n^2) per file and took the
/// whole-tree check from seconds to minutes. Indexing once is the fix.
fn lineIndex(gpa: Allocator, text: []const u8) Allocator.Error![][]const u8 {
    var lines: std.ArrayList([]const u8) = .empty;
    errdefer lines.deinit(gpa);
    var it = std.mem.splitScalar(u8, text, '\n');
    while (it.next()) |l| try lines.append(gpa, l);
    return lines.toOwnedSlice(gpa);
}

/// THE MAP LAW: for every rendered line, the tokens of that line must equal the
/// tokens of the source line the map points at. Checked per line, not per file,
/// so a map that is off by one anywhere is caught exactly where it is wrong.
///
/// THE COLUMN LAW, checked in the same pass: the rendered line must be a byte
/// PREFIX of its source line once trailing whitespace is discounted. That is
/// what makes a column need no mapping, and it is checked rather than assumed.
fn verifyMap(gpa: Allocator, src: []const u8, mr: []const u8, map: []const u32) Allocator.Error!?LineMismatch {
    const src_lines = try lineIndex(gpa, src);
    defer gpa.free(src_lines);
    const mr_lines = try lineIndex(gpa, mr);
    defer gpa.free(mr_lines);

    var buf_a: std.ArrayList(u8) = .empty;
    defer buf_a.deinit(gpa);
    var buf_b: std.ArrayList(u8) = .empty;
    defer buf_b.deinit(gpa);

    for (map, 0..) |source_line, i| {
        if (i >= mr_lines.len or source_line == 0 or source_line > src_lines.len) return .{
            .rendered_line = @intCast(i + 1),
            .source_line = source_line,
            .why = "map entry points outside the file",
        };
        const ml = mr_lines[i];
        const sl = src_lines[source_line - 1];

        const ml_trim = std.mem.trimEnd(u8, ml, " \t\r");
        const sl_trim = std.mem.trimEnd(u8, sl, " \t\r");
        if (!std.mem.startsWith(u8, sl_trim, ml_trim)) return .{
            .rendered_line = @intCast(i + 1),
            .source_line = source_line,
            .why = "rendered line is not a byte prefix of its source line (column law)",
        };

        buf_a.clearRetainingCapacity();
        try buf_a.appendSlice(gpa, ml);
        try buf_a.append(gpa, 0);
        buf_b.clearRetainingCapacity();
        try buf_b.appendSlice(gpa, sl);
        try buf_b.append(gpa, 0);
        const a = buf_a.items[0 .. buf_a.items.len - 1 :0];
        const b = buf_b.items[0 .. buf_b.items.len - 1 :0];

        var ta: Tokenizer = .init(a);
        var tb: Tokenizer = .init(b);
        while (true) {
            const x = ta.next();
            var y = tb.next();
            while (y.tag == .doc_comment or y.tag == .container_doc_comment) y = tb.next();
            if (x.tag != y.tag or !std.mem.eql(u8, a[x.loc.start..x.loc.end], b[y.loc.start..y.loc.end])) return .{
                .rendered_line = @intCast(i + 1),
                .source_line = source_line,
                .why = "token stream of the rendered line differs from its source line",
            };
            if (x.tag == .eof) break;
        }
    }
    return null;
}

fn countTokens(s: [:0]const u8) usize {
    var t: Tokenizer = .init(s);
    var n: usize = 0;
    while (true) : (n += 1) if (t.next().tag == .eof) return n;
}

// ---------------------------------------------------------------- hashing

fn hashHex(bytes: []const u8) [64]u8 {
    var digest: [Sha256.digest_length]u8 = undefined;
    Sha256.hash(bytes, &digest, .{});
    var hex: [64]u8 = undefined;
    _ = std.fmt.bufPrint(&hex, "{x}", .{&digest}) catch unreachable;
    return hex;
}

// ---------------------------------------------------------------- HR output

/// `std.ArrayList` is unmanaged here and carries no `writer`, so formatted
/// appends go through one small helper rather than a version-specific adapter.
fn ap(gpa: Allocator, list: *std.ArrayList(u8), comptime fmt: []const u8, args: anytype) Allocator.Error!void {
    const s = try std.fmt.allocPrint(gpa, fmt, args);
    defer gpa.free(s);
    try list.appendSlice(gpa, s);
}

fn writeHr(gpa: Allocator, rel: []const u8, comments: []const Comment) Allocator.Error![]u8 {
    var out: std.ArrayList(u8) = .empty;
    errdefer out.deinit(gpa);
    try ap(gpa, &out, "# {s}\n\nComments only, in source order. Each block is labelled with the\nline it starts on IN THE ORIGINAL FILE, so `{s}:<line>` addresses it.\n", .{ rel, rel });
    if (comments.len == 0) {
        try out.appendSlice(gpa, "\n_No comments in this file._\n");
        return out.toOwnedSlice(gpa);
    }
    var i: usize = 0;
    while (i < comments.len) {
        // group physically consecutive comment lines into one block
        var j = i + 1;
        while (j < comments.len and comments[j].line == comments[j - 1].line + 1) j += 1;
        try ap(gpa, &out, "\n## L{d}\n\n```zig\n", .{comments[i].line});
        for (comments[i..j]) |c| try ap(gpa, &out, "{s}\n", .{c.text});
        try out.appendSlice(gpa, "```\n");
        i = j;
    }
    return out.toOwnedSlice(gpa);
}

// ---------------------------------------------------------------- driver

const Row = struct {
    path: []const u8,
    src_sha256: []const u8,
    mr_sha256: []const u8,
    hr_sha256: []const u8,
    src_bytes: usize,
    mr_bytes: usize,
    src_lines: usize,
    mr_lines: usize,
    rewritten: bool,

    fn before(_: void, a: Row, b: Row) bool {
        return std.mem.lessThan(u8, a.path, b.path);
    }

    fn sameProjection(a: Row, b: Row) bool {
        inline for (@typeInfo(Row).@"struct".field_names) |name| {
            // The previous render's write decision is historical.
            if (comptime std.mem.eql(u8, name, "rewritten")) continue;
            const left = @field(a, name);
            const right = @field(b, name);
            if (@TypeOf(left) == []const u8) {
                if (!std.mem.eql(u8, left, right)) return false;
            } else if (left != right) return false;
        }
        return true;
    }
};

const Manifest = struct {
    renderer_version: []const u8,
    mode: Mode,
    out: []const u8,
    files: []Row,

    fn matches(expected: Manifest, actual: Manifest) bool {
        // A caller may address the same output via a different path. The
        // stored output spelling is provenance. Check the contents by name.
        if (!std.mem.eql(u8, expected.renderer_version, actual.renderer_version) or
            expected.mode != actual.mode or expected.files.len != actual.files.len) return false;
        std.mem.sort(Row, actual.files, {}, Row.before);
        for (expected.files, actual.files) |a, b| if (!a.sameProjection(b)) return false;
        return true;
    }
};

fn inside(path: []const u8, dir: []const u8) bool {
    return dir.len != 0 and std.mem.startsWith(u8, path, dir) and
        (path.len == dir.len or std.fs.path.isSep(dir[dir.len - 1]) or std.fs.path.isSep(path[dir.len]));
}

fn guardOutput(arena: Allocator, root: []const u8, output: []const u8, dirs: []const []const u8) !void {
    if (inside(root, output)) fatal("refusing to write over the source root '{s}'", .{root});
    for (dirs) |sub| {
        const source = try std.fs.path.resolve(arena, &.{ root, sub });
        if (inside(output, source) or inside(source, output))
            fatal("output '{s}' overlaps input '{s}'", .{ output, source });
    }
}

fn countLines(s: []const u8) usize {
    return std.mem.count(u8, s, "\n") + 1;
}

pub fn main(init: std.process.Init) !void {
    const gpa = init.gpa;
    const arena = init.arena.allocator();
    const io = init.io;
    const args = try init.minimal.args.toSlice(arena);

    var root: []const u8 = ".";
    var out_dir_path: ?[]const u8 = null;
    var mode: ?Mode = null;
    var verify = false;
    var check_only = false;
    var tokenize_only = false;
    var quiet = false;
    var dirs: std.ArrayList([]const u8) = .empty;

    var i: usize = 1;
    while (i < args.len) : (i += 1) {
        const a = args[i];
        if (std.mem.eql(u8, a, "--root")) {
            i += 1;
            if (i >= args.len) fatal("--root needs a value", .{});
            root = args[i];
        } else if (std.mem.eql(u8, a, "--out")) {
            i += 1;
            if (i >= args.len) fatal("--out needs a value", .{});
            out_dir_path = args[i];
        } else if (std.mem.eql(u8, a, "--mode")) {
            i += 1;
            if (i >= args.len) fatal("--mode needs a value", .{});
            mode = std.meta.stringToEnum(Mode, args[i]) orelse
                fatal("--mode must be 'keep' or 'compact', got '{s}'", .{args[i]});
        } else if (std.mem.eql(u8, a, "--dir")) {
            i += 1;
            if (i >= args.len) fatal("--dir needs a value", .{});
            try dirs.append(arena, args[i]);
        } else if (std.mem.eql(u8, a, "--verify")) {
            verify = true;
        } else if (std.mem.eql(u8, a, "--check")) {
            check_only = true;
            verify = true;
        } else if (std.mem.eql(u8, a, "--tokenize-only")) {
            tokenize_only = true;
        } else if (std.mem.eql(u8, a, "--quiet")) {
            quiet = true;
        } else if (std.mem.eql(u8, a, "--help") or std.mem.eql(u8, a, "-h")) {
            std.debug.print("{s}", .{usage});
            return;
        } else fatal("unrecognized argument '{s}'\n{s}", .{ a, usage });
    }

    // Both are REQUIRED and refused by name. `--mode` in particular is never
    // defaulted: which line mode a tree was rendered in changes what every
    // compiler diagnostic's line number means, and that must be a stated choice.
    const out_path = out_dir_path orelse fatal("--out is required\n{s}", .{usage});
    const line_mode = mode orelse fatal("--mode is required (keep|compact); refusing to pick one for you\n{s}", .{usage});
    if (dirs.items.len == 0) {
        try dirs.append(arena, "src");
        try dirs.append(arena, "lib");
    }

    var stdout_buf: [4096]u8 = undefined;
    var stdout_writer = Io.File.stdout().writerStreaming(io, &stdout_buf);
    const out = &stdout_writer.interface;

    // std.fs has no cwd() here; the current path comes from `process` via `Io`.
    const cwd_abs = try std.process.currentPathAlloc(io, arena);
    const root_abs = try std.fs.path.resolve(arena, &.{ cwd_abs, root });
    var root_dir = try Io.Dir.cwd().openDir(io, root, .{});
    defer root_dir.close(io);
    if (tokenize_only and check_only) fatal("--check and --tokenize-only are mutually exclusive", .{});
    for (dirs.items) |sub| {
        if (sub.len == 0 or std.fs.path.isAbsolute(sub)) fatal("--dir must name a relative subtree", .{});
        var parts = std.fs.path.componentIterator(sub);
        while (parts.next()) |part| {
            if (std.mem.eql(u8, part.name, "..") or std.mem.eql(u8, part.name, "."))
                fatal("--dir must stay under the source root: '{s}'", .{sub});
        }
    }
    if (!check_only and !tokenize_only) {
        const out_abs = try std.fs.path.resolve(arena, &.{ cwd_abs, out_path });
        try guardOutput(arena, root_abs, out_abs, dirs.items);
        try Io.Dir.cwd().createDirPath(io, out_path);
        // Check the actual directories too, including an aliased output.
        const real_root = try Io.Dir.cwd().realPathFileAlloc(io, root, arena);
        const real_out = try Io.Dir.cwd().realPathFileAlloc(io, out_path, arena);
        try guardOutput(arena, real_root, real_out, dirs.items);
        for (dirs.items) |sub| {
            const real_sub = try root_dir.realPathFileAlloc(io, sub, arena);
            if (inside(real_out, real_sub) or inside(real_sub, real_out))
                fatal("output '{s}' overlaps input '{s}'", .{ real_out, real_sub });
        }
    }
    var dest = Io.Dir.cwd().openDir(io, if (tokenize_only) root else out_path, .{}) catch |err|
        fatal("cannot open output '{s}': {s}", .{ out_path, @errorName(err) });
    defer dest.close(io);

    var rows: std.ArrayList(Row) = .empty;
    defer rows.deinit(gpa);

    var total_src: usize = 0;
    var total_mr: usize = 0;
    var total_tokens: usize = 0;
    var total_dropped: usize = 0;
    var mismatches: usize = 0;
    var rewritten: usize = 0;
    var mirrored: usize = 0;
    var zig_seen: usize = 0;
    var mirrored_bytes: usize = 0;
    var line_mismatches: usize = 0;
    var map_mismatches: usize = 0;
    var map_lines: usize = 0;
    var map_bytes: usize = 0;

    for (dirs.items) |sub| {
        var sd = root_dir.openDir(io, sub, .{ .iterate = true }) catch |err|
            fatal("cannot open '{s}/{s}': {s}", .{ root, sub, @errorName(err) });
        defer sd.close(io);
        var walker = try sd.walk(gpa);
        defer walker.deinit();

        while (try walker.next(io)) |entry| {
            if (entry.kind != .file) continue;

            const rel = try std.fmt.allocPrint(gpa, "{s}/{s}", .{ sub, entry.path });
            defer gpa.free(rel);

            // Everything that is not Zig source is MIRRORED byte-for-byte. The
            // renderer has no opinion about a C header or a `.zon` value and must
            // not acquire one; it only has to make the tree complete.
            if (!std.mem.endsWith(u8, entry.basename, ".zig")) {
                if (tokenize_only) continue;
                const blob = try root_dir.readFileAlloc(io, rel, gpa, .limited(1 << 31));
                defer gpa.free(blob);
                mirrored += 1;
                mirrored_bytes += blob.len;
                if (!check_only) {
                    if (try writeIfDifferent(io, dest, gpa, rel, blob)) rewritten += 1;
                } else {
                    const there = dest.readFileAlloc(io, rel, gpa, .limited(1 << 31)) catch |err|
                        fatal("--check: mirrored file missing from the rendered tree: '{s}': {s}", .{ rel, @errorName(err) });
                    defer gpa.free(there);
                    if (!std.mem.eql(u8, there, blob)) {
                        mismatches += 1;
                        try out.print("MIRROR MISMATCH {s}: rendered copy differs from source\n", .{rel});
                    }
                }
                continue;
            }

            const src = try root_dir.readFileAllocOptions(
                io,
                rel,
                gpa,
                .limited(1 << 30),
                .of(u8),
                0,
            );
            defer gpa.free(src);

            if (tokenize_only) {
                total_tokens += countTokens(src);
                total_src += src.len;
                zig_seen += 1;
                continue;
            }

            const r = render(gpa, src, line_mode) catch |err| switch (err) {
                error.UnexpectedByteBetweenTokens => fatal(
                    "REFUSED: {s} has a byte between two tokens that is neither whitespace nor a comment. " ++
                        "This renderer will not drop bytes it does not understand.",
                    .{rel},
                ),
                else => |e| return e,
            };
            defer gpa.free(r.mr);
            defer gpa.free(r.comments);
            defer gpa.free(r.map);

            // In --check mode the thing under test is the tree ON DISK, not the
            // bytes we just produced: a rendered file that was corrupted after
            // the fact must be caught, and re-rendering it would silently heal it.
            const subject: [:0]const u8 = if (check_only)
                dest.readFileAllocOptions(io, rel, gpa, .limited(1 << 30), .of(u8), 0) catch |err|
                    fatal("--check: cannot read rendered '{s}': {s}", .{ rel, @errorName(err) })
            else
                r.mr;
            defer if (check_only) gpa.free(@constCast(subject));

            if (verify) {
                total_tokens += countTokens(subject);
                if (verifyTokens(src, subject)) |m| {
                    mismatches += 1;
                    try out.print(
                        "MISMATCH {s}: token #{d} src={s} '{s}' mr={s} '{s}'\n",
                        .{ rel, m.index, m.src_tag, m.src_text, m.mr_tag, m.mr_text },
                    );
                }
            }

            const src_lines = countLines(src);
            const mr_lines = countLines(subject);
            if (line_mode == .keep and src_lines != mr_lines) {
                line_mismatches += 1;
                try out.print("LINE MISMATCH {s}: src {d} vs mr {d}\n", .{ rel, src_lines, mr_lines });
            }

            const hr = try writeHr(gpa, rel, r.comments);
            defer gpa.free(hr);

            // The map is a product of rendering, emitted for every rendered
            // file: `compact` carries an explicit table, `keep` records only the
            // source path, because even there the PATH differs and a diagnostic
            // must never name the rendered tree.
            // The sidecar records the ABSOLUTE source path. It has to be
            // self-sufficient at error time -- that is the whole reason it is a
            // sidecar and not a table -- and the reporter has no other way to
            // learn where the tree was rendered from. The rendered tree is a
            // build-time artifact of one machine, so this costs nothing that was
            // portable to begin with.
            const src_abs = try std.fs.path.resolve(gpa, &.{ root_abs, rel });
            defer gpa.free(src_abs);
            const map_kind: LineMap.Kind = if (line_mode == .compact) .explicit else .identity;
            const map_bytes_buf = try LineMap.serialize(gpa, map_kind, src_abs, r.map);
            defer gpa.free(map_bytes_buf);
            map_lines += r.map.len;
            map_bytes += map_bytes_buf.len;

            if (verify and line_mode == .compact) {
                if (try verifyMap(gpa, src, r.mr, r.map)) |m| {
                    map_mismatches += 1;
                    try out.print("MAP MISMATCH {s}: rendered line {d} -> source line {d}: {s}\n", .{ rel, m.rendered_line, m.source_line, m.why });
                }
            }

            const hr_rel = try std.fmt.allocPrint(gpa, "hr/{s}.md", .{rel});
            defer gpa.free(hr_rel);
            const map_rel = try std.fmt.allocPrint(gpa, "{s}{s}", .{ rel, LineMap.extension });
            defer gpa.free(map_rel);
            var did = false;
            if (check_only) {
                // Equal tokens alone allow column drift. Compare each product
                // with the bytes its own renderer produced for this source.
                if (!std.mem.eql(u8, subject, r.mr)) {
                    mismatches += 1;
                    try out.print("RENDER MISMATCH {s}\n", .{rel});
                }
                for ([_][]const u8{ hr_rel, map_rel }, [_][]const u8{ hr, map_bytes_buf }) |file, expected| {
                    const disk = dest.readFileAlloc(io, file, gpa, .limited(1 << 30)) catch |err|
                        fatal("--check: cannot read '{s}': {s}", .{ file, @errorName(err) });
                    defer gpa.free(disk);
                    if (!std.mem.eql(u8, disk, expected)) {
                        mismatches += 1;
                        try out.print("SIDECAR MISMATCH {s}\n", .{file});
                    }
                }
            } else {
                did = try writeIfDifferent(io, dest, gpa, rel, r.mr);
                _ = try writeIfDifferent(io, dest, gpa, hr_rel, hr);
                _ = try writeIfDifferent(io, dest, gpa, map_rel, map_bytes_buf);
                if (did) rewritten += 1;
            }

            total_src += src.len;
            total_mr += subject.len;
            total_dropped += r.lines_dropped;

            try rows.append(gpa, .{
                .path = try arena.dupe(u8, rel),
                .src_sha256 = try arena.dupe(u8, &hashHex(src)),
                .mr_sha256 = try arena.dupe(u8, &hashHex(r.mr)),
                .hr_sha256 = try arena.dupe(u8, &hashHex(hr)),
                .src_bytes = src.len,
                .mr_bytes = subject.len,
                .src_lines = src_lines,
                .mr_lines = mr_lines,
                .rewritten = did,
            });
        }
    }

    if (tokenize_only) {
        try out.print("tokenize_only files={d} bytes={d} tokens={d}\n", .{ zig_seen, total_src, total_tokens });
        try out.flush();
        return;
    }
    std.mem.sort(Row, rows.items, {}, Row.before);
    const manifest: Manifest = .{
        .renderer_version = renderer_version,
        .mode = line_mode,
        .out = out_path,
        .files = rows.items,
    };
    const manifest_path = "MANIFEST.json";
    if (check_only) {
        const disk = dest.readFileAlloc(io, manifest_path, gpa, .limited(1 << 30)) catch |err|
            fatal("--check: cannot read " ++ manifest_path ++ ": {s}", .{@errorName(err)});
        defer gpa.free(disk);
        const parsed = std.json.parseFromSlice(Manifest, gpa, disk, .{}) catch |err|
            fatal("MANIFEST MISMATCH: {s}", .{@errorName(err)});
        defer parsed.deinit();
        if (!manifest.matches(parsed.value)) {
            mismatches += 1;
            try out.writeAll("MANIFEST MISMATCH: mode, version or source rows differ\n");
        }
    } else {
        const encoded = try std.json.Stringify.valueAlloc(gpa, manifest, .{ .whitespace = .indent_2 });
        defer gpa.free(encoded);
        _ = try writeIfDifferent(io, dest, gpa, manifest_path, encoded);
    }

    if (!quiet) {
        // A corrupted on-disk projection can be longer than its source.
        // A diagnostic must still reach the caller in that case.
        const removed = @as(i128, total_src) - @as(i128, total_mr);
        const percent: f64 = if (total_src == 0) 0 else @as(f64, @floatFromInt(removed)) * 100.0 / @as(f64, @floatFromInt(total_src));
        try out.print("zig_files={d} mirrored={d} ({d} bytes) rewritten={d} src_bytes={d} mr_bytes={d} removed={d} ({d:.2}%)\n", .{
            rows.items.len, mirrored, mirrored_bytes, rewritten, total_src, total_mr, removed, percent,
        });
        if (line_mode == .compact) try out.print("lines_dropped={d} map_lines={d} map_bytes={d}\n", .{ total_dropped, map_lines, map_bytes });
        if (line_mode == .keep) try out.print("line_mismatches={d}\n", .{line_mismatches});
        if (verify) try out.print("tokens_compared={d} mismatches={d}\n", .{ total_tokens, mismatches });
        if (verify and line_mode == .compact) try out.print("map_lines_checked={d} map_mismatches={d}\n", .{ map_lines, map_mismatches });
    }
    try out.flush();

    if (mismatches != 0 or line_mismatches != 0 or map_mismatches != 0) std.process.exit(1);
}

/// Write only when the bytes actually differ, so an unchanged render leaves the
/// mtime alone and the zig cache stays warm.
fn writeIfDifferent(io: Io, dest: Io.Dir, gpa: Allocator, rel: []const u8, bytes: []const u8) !bool {
    if (std.fs.path.dirname(rel)) |d| try dest.createDirPath(io, d);
    if (dest.readFileAlloc(io, rel, gpa, .limited(1 << 30))) |old| {
        defer gpa.free(old);
        if (std.mem.eql(u8, old, bytes)) return false;
    } else |err| switch (err) {
        error.FileNotFound => {},
        else => return err,
    }
    // Publish a complete file. A pre-existing hard link must never turn a
    // generated output into an in-place edit of the original.
    var file = try dest.createFileAtomic(io, rel, .{ .replace = true });
    defer file.deinit(io);
    try file.file.writeStreamingAll(io, bytes);
    try file.replace(io);
    return true;
}
