//! Test with -fno-llvm on x86_64-macos. Function alignment alone cannot
//! satisfy a global whose type has a stronger ABI alignment.
const std = @import("std");

noinline fn checkAddress(value: usize, alignment: usize) !void {
    if (value % alignment != 0) return error.MisalignedGlobal;
}

test "the testing allocator has its declared alignment and can allocate" {
    const expected = @alignOf(@TypeOf(std.testing.allocator_instance));
    const address = @intFromPtr(std.testing.allocator.ptr);
    std.debug.print("allocator alignment={d}, residue={d}\n", .{ expected, address % expected });
    try checkAddress(address, expected);
    const bytes = try std.testing.allocator.alloc(u8, 17);
    defer std.testing.allocator.free(bytes);
    @memset(bytes, 9);
    try std.testing.expectEqual(@as(u8, 9), bytes[16]);
}
