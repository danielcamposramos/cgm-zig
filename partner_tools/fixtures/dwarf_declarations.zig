//! Each captured declaration can have several concrete instances.
//! Choice aliases a record or enum. Mixed produces distinct declaration tags.
const std = @import("std");

fn Family(comptime T: type, comptime use_record: bool) type {
    return struct {
        const Alias = T;
        const Node = struct { value: Alias };
        const Code = enum(T) { left, right };
        const Payload = union { bits: T, code: Code };
        const Choice = if (use_record) struct { count: T } else enum(T) { zero, one };
        const Mixed = if (use_record) T else @as(T, 3);
        const bias: T = @sizeOf(T);
        var seen: T = 0;

        noinline fn inspect(input: Alias) u32 {
            const node: Node = .{ .value = input };
            const payload: Payload = .{ .bits = node.value };
            const code: Code = .right;
            const choice: Choice = if (use_record) .{ .count = 1 } else .one;
            seen = payload.bits + bias;
            const extra = if (use_record) choice.count else @backingInt(choice);
            const bonus = if (use_record) @as(Mixed, 3) else Mixed;
            return seen + @backingInt(code) + extra + bonus;
        }
    };
}

pub fn main() void {
    const a = Family(u8, true).inspect(1);
    const b = Family(u16, false).inspect(2);
    const c = Family(u32, true).inspect(3);
    std.debug.print("{d}\n", .{a + b + c});
}
