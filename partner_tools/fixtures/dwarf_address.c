// Two unreachable functions expose an erroneous shared low PC after GC.
__attribute__((noinline)) int dropped(int a) { return a * 2 + 7; }
__attribute__((noinline)) int unused(int b) { return b + 5; }
__attribute__((noinline)) int retained(int c) { return c + 9; }
int entry(void) { return retained(33); }
