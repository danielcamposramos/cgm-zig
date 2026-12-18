# A collected DTPOFF32 relocation owns four bytes. The following word
# is independent data and must survive the relocation unchanged.
.section .text.main,"ax",@progbits
.global _start
.type _start,@function
_start:
    mov $60, %eax
    xor %edi, %edi
    syscall

.section .tdata.dead,"awT",@progbits
.type dropped,@tls_object
dropped:
    .long 0

.section .debug_tls_probe,"",@progbits
    .long dropped@dtpoff
    .long 0x31415926
    .quad dropped@dtpoff
    .long 0x27182818
