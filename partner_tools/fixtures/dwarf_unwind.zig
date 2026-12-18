const std = @import("std");

fn Family(comptime T: type) type {
    return struct {
        noinline fn live(input: T) T {
            std.debug.dumpCurrentStackTrace(.{});
            return input + 1;
        }
    };
}

pub fn main() void {
    const answer = Family(u32).live(41);
    std.debug.print("trace returned {d}\n", .{answer});
}
