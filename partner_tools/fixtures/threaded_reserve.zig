//! A held job makes admission observable without measuring how fast the host is.
//! Exercise both future and group paths in each arrival order.
const std = @import("std");
const builtin = @import("builtin");
const Io = std.Io;
const Id = std.Thread.Id;
const expect = std.testing.expect;

const Gate = struct {
    caller: Id = undefined,
    started: Io.Event = .unset,
    release: Io.Event = .unset,
    owner: Id = undefined,
    canceled: bool = false,
    group: Io.Group = .init,
    pending: ?Io.Future(void) = null,

    fn start(g: *Gate, io: Io, order: Order, form: Choice) !void {
        g.caller = std.Thread.getCurrentId();
        switch (form) {
            .future => g.pending = switch (order) {
                .bulk_first => io.async(hold, .{ g, io }),
                .concurrent_first => try io.concurrent(hold, .{ g, io }),
            },
            .group => switch (order) {
                .bulk_first => g.group.async(io, hold, .{ g, io }),
                .concurrent_first => try g.group.concurrent(io, hold, .{ g, io }),
            },
        }
        g.started.waitUncancelable(io);
    }

    fn hold(g: *Gate, io: Io) void {
        g.owner = std.Thread.getCurrentId();
        const inline_call = g.owner == g.caller;
        g.started.set(io);
        // A bad admission must fail the assertion without blocking the caller.
        if (inline_call) return;
        g.release.wait(io) catch {
            g.canceled = true;
        };
    }

    fn finish(g: *Gate, io: Io) void {
        g.release.set(io);
        if (g.pending) |*task| task.await(io) else g.group.await(io) catch unreachable;
    }

    fn cancel(g: *Gate, io: Io) void {
        if (g.pending) |*task| task.cancel(io) else g.group.cancel(io);
    }
};

fn record(id: *Id) void {
    id.* = std.Thread.getCurrentId();
}

const Choice = enum { future, group };
const Order = enum { concurrent_first, bulk_first };

fn probe(order: Order, first: Choice, second: Choice, reserve: usize) !bool {
    var pool = Io.Threaded.init(std.testing.allocator, .{
        .async_limit = .limited(2),
        .concurrent_limit = .limited(2),
        .concurrent_reserve = reserve,
    });
    defer pool.deinit();
    const io = pool.io();
    var gate: Gate = .{};
    try gate.start(io, order, first);
    defer gate.finish(io);
    try expect(gate.owner != gate.caller);

    var owner: Id = undefined;
    switch (second) {
        .group => {
            var work: Io.Group = .init;
            work.async(io, record, .{&owner});
            try work.await(io);
        },
        .future => {
            var work = io.async(record, .{&owner});
            work.await(io);
        },
    }
    try expect(owner != gate.owner);
    if (order == .bulk_first and reserve == 1) {
        // The second bulk job must run inline. The late concurrent job must
        // still get the remaining worker while the first bulk job is held.
        try expect(owner == gate.caller);
        var late_id: Id = undefined;
        var late = try io.concurrent(record, .{&late_id});
        late.await(io);
        try expect(late_id != gate.caller and late_id != gate.owner);
    }
    return owner != gate.caller;
}

fn exercise(order: Order, reserve: usize, parallel: bool) !void {
    if (builtin.single_threaded) return error.SkipZigTest;
    const forms = std.enums.values(Choice);
    for (forms) |first| {
        for (forms) |second| {
            try std.testing.expectEqual(parallel, try probe(order, first, second, reserve));
        }
    }
}

test "threaded reserve leaves a slot for a late concurrent job" {
    try exercise(.bulk_first, 1, false);
}

test "threaded reserve releases unused capacity after a claim" {
    try exercise(.concurrent_first, 1, true);
}

test "threaded reserve preserves zero and saturation" {
    try exercise(.bulk_first, 0, true);
    try exercise(.concurrent_first, 0, true);
    try exercise(.concurrent_first, 2, false);
    try exercise(.concurrent_first, 3, false);
}

fn cancelPair(first: Choice, second: Choice) !void {
    var pool = Io.Threaded.init(std.testing.allocator, .{
        .async_limit = .limited(2),
        .concurrent_limit = .limited(2),
        .concurrent_reserve = 1,
    });
    // Deinit joins both workers and asserts that both counters returned to zero.
    defer pool.deinit();
    const io = pool.io();
    var a: Gate = .{};
    var b: Gate = .{};
    try a.start(io, .concurrent_first, first);
    errdefer a.cancel(io);
    try expect(a.owner != a.caller);
    try b.start(io, .bulk_first, second);
    errdefer b.cancel(io);
    try expect(b.owner != b.caller and b.owner != a.owner);

    // A rejected submission must leave the occupied slots unchanged.
    var id: Id = undefined;
    if (io.concurrent(record, .{&id})) |job| {
        var extra = job;
        extra.await(io);
        return error.UnexpectedWorker;
    } else |err| try std.testing.expectEqual(error.ConcurrencyUnavailable, err);
    var group: Io.Group = .init;
    defer group.cancel(io);
    try std.testing.expectError(error.ConcurrencyUnavailable, group.concurrent(io, record, .{&id}));

    pool.setAsyncLimit(.limited(0));
    a.cancel(io);
    b.cancel(io);
    try expect(a.canceled and b.canceled);
}

test "threaded reserve survives rejected submissions, a shrinking limit and cancellation" {
    if (builtin.single_threaded) return error.SkipZigTest;
    const forms = std.enums.values(Choice);
    for (forms) |first| {
        for (forms) |second| try cancelPair(first, second);
    }
}
