// Independent freestanding C caller and callee for the AArch64 boundary.
typedef unsigned long long U;

// The freestanding harness also supplies the ABI's block-copy primitive.
void *memcpy(void *dst, const void *src, __SIZE_TYPE__ n) {
    for (__SIZE_TYPE__ i = 0; i < n; i++)
        ((unsigned char *)dst)[i] = ((const unsigned char *)src)[i];
    return dst;
}
typedef struct { unsigned char bytes[16]; } Full;
typedef struct { unsigned tag; unsigned char bytes[9]; } Cross;
typedef struct { U first, second; } Pair;
extern U observeFull(Full);
extern U observeCross(Cross);
extern U observePair(U, U, U, U, U, U, U, Pair, U);
extern U stacked(U, U, U, U, U, U, U, U, U, Pair);
extern U outStack(Pair);
extern U chooseWord(U, U);
U acceptStack(U a, U b, U c, U d, U e, U f, U g, U h, U i, Pair x) {
    return a + b + c + d + e + f + g + h + i + x.first + x.second;
}
extern Full copyBytes(Full);
extern U returnTrip(Full, Pair);
extern U packPair(unsigned, unsigned);
extern unsigned highWord(U);
extern U checkVariant(U);
extern unsigned replaceLow(U *, unsigned);
typedef union { unsigned char bytes[28]; unsigned value; } Payload;
typedef struct { Payload payload; unsigned guard; } Envelope;
extern unsigned checkEnvelope(const volatile Envelope *);
U acceptFull(Full x) {
    return x.bytes[0] + x.bytes[7] + x.bytes[8] + x.bytes[15];
}
U acceptPair(U a, U b, U c, U d, U e, U f, U g, Pair x, U last) {
    return a + b + c + d + e + f + g + x.first + x.second + last;
}
static int check(void) {
    Full full = {{1,0,0,0,0,0,0,2,4,0,0,0,0,0,0,8}};
    if (observeFull(full) != 15) return 41;
    if (observeCross((Cross){100, {1,0,0,2,4,0,0,0,8}}) != 115) return 42;
    if (observePair(1,2,3,4,5,6,7,(Pair){31,37},59) != 155) return 43;
    Full y = copyBytes(full);
    for (int i=0; i<16; i++) if (y.bytes[i] != full.bytes[i]) return 44;
    U bits = packPair(0x7fffffff, 0x8000002a);
    if (bits != 0x8000002a7fffffffULL || highWord(bits) != 0x8000002a) return 46;
    if (replaceLow(&bits, 0xffffffff) != 0x8000002a || bits != 0x8000002affffffffULL) return 47;
    Envelope record = {{.value = 0xdeadbeef}, 0x31415926};
    if (checkEnvelope(&record) != (0xdeadbeef ^ 0x31415926)) return 48;
    if (checkVariant(0) != 17 || checkVariant(bits) != bits) return 49;
    if (stacked(1,2,3,4,5,6,7,8,9,(Pair){31,37}) != 113) return 50;
    if (outStack((Pair){31,37}) != 113) return 51;
    if (chooseWord(11,13) != 11 || chooseWord(13,11) != 11) return 52;
    U round_trip = returnTrip(full, (Pair){31,37});
#ifdef WRONG_EXPECTATION
    if (round_trip != 171) return 45;
#else
    if (round_trip != 170) return 45;
#endif
    return 0;
}
void _start(void) {
    register long result __asm__("x0") = check();
    register long exit_number __asm__("x8") = 93;
    __asm__ volatile("svc #0" : : "r"(result), "r"(exit_number) : "memory");
    __builtin_unreachable();
}
