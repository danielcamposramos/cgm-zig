const Full = extern struct { bytes: [16]u8 };
const Cross = extern struct { tag: u32, bytes: [9]u8 };
const Pair = extern struct { first: u64, second: u64 };

export fn observeFull(x: Full) u64 {
    return @as(u64, x.bytes[0]) +% x.bytes[7] +% x.bytes[8] +% x.bytes[15];
}
export fn observeCross(x: Cross) u64 {
    return @as(u64, x.tag) +% x.bytes[0] +% x.bytes[3] +% x.bytes[4] +% x.bytes[8];
}
export fn observePair(a: u64, b: u64, c: u64, d: u64, e: u64, f: u64, g: u64, x: Pair, last: u64) u64 {
    return a +% b +% c +% d +% e +% f +% g +% x.first +% x.second +% last;
}
export fn stacked(a: u64, b: u64, c: u64, d: u64, e: u64, f: u64, g: u64, h: u64, i: u64, x: Pair) u64 {
    return a +% b +% c +% d +% e +% f +% g +% h +% i +% x.first +% x.second;
}

extern fn acceptStack(a: u64, b: u64, c: u64, d: u64, e: u64, f: u64, g: u64, h: u64, i: u64, x: Pair) u64;

export fn outStack(x: Pair) u64 {
    return acceptStack(1, 2, 3, 4, 5, 6, 7, 8, 9, x);
}

export fn chooseWord(a: u64, b: u64) u64 {
    return if (a < b) a else b;
}

export fn copyBytes(x: Full) Full {
    return x;
}

extern fn acceptFull(x: Full) u64;
extern fn acceptPair(a: u64, b: u64, c: u64, d: u64, e: u64, f: u64, g: u64, x: Pair, last: u64) u64;

export fn returnTrip(x: Full, y: Pair) u64 {
    return acceptFull(x) +% acceptPair(1, 2, 3, 4, 5, 6, 7, y, 59);
}

const Packed = packed struct(u64) { low: u32, high: u32 };

export fn packPair(low: u32, high: u32) u64 {
    return @bitCast(Packed{ .low = low, .high = high });
}

export fn highWord(bits: u64) u32 {
    const record: Packed = @bitCast(bits);
    return record.high;
}

export fn replaceLow(bits: *u64, low: u32) u32 {
    const record: *Packed = @ptrCast(bits);
    record.low = low;
    return record.high;
}

const Payload = extern union { bytes: [28]u8, value: u32 };
const Envelope = extern struct { payload: Payload, guard: u32 };

export fn checkEnvelope(input: *const volatile Envelope) u32 {
    const record = input.*;
    return record.guard ^ record.payload.value;
}

const Choice = union(enum) { empty, full: u64 };

noinline fn choose(value: u64) Choice {
    return if (value == 0) .empty else .{ .full = value };
}

export fn checkVariant(value: u64) u64 {
    return switch (choose(value)) {
        .empty => 17,
        .full => |v| v,
    };
}
