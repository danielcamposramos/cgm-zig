//! A held job makes admission observable without measuring how fast the host is.
//! Exercise both future and group paths in each arrival order.
const std = @import("std");
const builtin = @import("builtin");
const Io = std.Io;
const Id = std.Thread.Id;
const expect = std.testing.expect;

const Gate = struct {
    caller: Id,
    started: Io.Event = .unset,
    release: Io.Event = .unset,
    owner: Id = undefined,

    fn hold(g: *Gate, io: Io) void {
        g.owner = std.Thread.getCurrentId();
        const inline_call = g.owner == g.caller;
        g.started.set(io);
        // A bad admission must fail the assertion without blocking the caller.
        if (!inline_call) g.release.waitUncancelable(io);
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
    var gate = Gate{ .caller = std.Thread.getCurrentId() };
    var group: Io.Group = .init;
    var pending: ?Io.Future(void) = null;
    switch (first) {
        .future => pending = switch (order) {
            .bulk_first => io.async(Gate.hold, .{ &gate, io }),
            .concurrent_first => try io.concurrent(Gate.hold, .{ &gate, io }),
        },
        .group => switch (order) {
            .bulk_first => group.async(io, Gate.hold, .{ &gate, io }),
            .concurrent_first => try group.concurrent(io, Gate.hold, .{ &gate, io }),
        },
    }
    defer {
        gate.release.set(io);
        if (pending) |*task| task.await(io) else group.await(io) catch unreachable;
    }
    gate.started.waitUncancelable(io);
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
