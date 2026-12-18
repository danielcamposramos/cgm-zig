//! Build on Intel macOS with -fno-llvm and run the result.
//! Exercise separate code, read-only data, initialized data and zero-fill.
//! A successful link alone misses loader failures before main.
const std = @import("std");

const label = "Mach-O segment order";
export var initialized: u32 = 0x1701;
export var zeros: [65536]u8 = @splat(0);

pub fn main() !void {
    const data: *volatile u32 = &initialized;
    const buf: *volatile [zeros.len]u8 = &zeros;
    if (data.* != 0x1701 or buf[0] != 0 or buf[zeros.len - 1] != 0)
        return error.DamagedInitialContents;
    buf[zeros.len - 1] = @truncate(data.* >> 8);
    data.* += 1;
    if (buf[zeros.len - 1] != 0x17 or data.* != 0x1702)
        return error.DamagedWritableContents;
    std.debug.print("{s} OK\n", .{label});
}
