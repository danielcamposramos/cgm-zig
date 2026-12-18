//! Run on Intel macOS with -fno-llvm. Copy the current thread-local
//! head into the first field of a live destination, then update the head.
//! Both the old value and the destination must survive the TLV lookup.
const std = @import("std");
const Frame = struct {
    parent: ?*Frame,
    owner: *usize,
    cursor: *usize,
    body: []const u32,
    index: usize,

    threadlocal var current: ?*Frame = null;

    noinline fn push(self: *Frame, owner: *usize, cursor: *usize, body: []const u32) void {
        self.* = .{
            .parent = current,
            .owner = owner,
            .cursor = cursor,
            .body = body,
            .index = 0,
        };
        current = self;
    }
};

test "Mach-O TLV lookup preserves a live aggregate destination" {
    var owner: usize = 7;
    var cursor: usize = 13;
    const body = [_]u32{ 31, 37 };
    var first: Frame = undefined;
    var second: Frame = undefined;
    defer Frame.current = null;
    first.push(&owner, &cursor, &body);
    try std.testing.expect(first.parent == null);
    try std.testing.expect(Frame.current == &first);
    second.push(&owner, &cursor, &body);
    try std.testing.expect(second.parent == &first);
    try std.testing.expect(Frame.current == &second);
    try std.testing.expect(second.owner == &owner and second.cursor == &cursor);
    try std.testing.expectEqualSlices(u32, &body, second.body);
}
