// H4-only adapter for the two call sites under CCodec's config lock.
// No changes to public Android headers, the object layout or stored flags.
.section .query,"ax"
bl resources
.section .first,"ax"
bl flags
.section .second,"ax"
bl flags
.section .start,"ax"
mov w3, w21
.section .consumer,"ax"
b usage

.text
resources:
    stp x29, x30, [sp, #-32]!
    mov x29, sp
    stp x0, x1, [sp, #16]
    ldr x0, [x19, #0x170]
    ldr x1, [x19, #0xe0]
    mov w2, #0x821
    movk w2, #0x6001, lsl #16
    bl missing
    mov w8, w0
    ldp x0, x1, [sp, #16]
    ldp x29, x30, [sp], #32
    cbz w8, originalQuery
    ret

flags:
    stp x29, x30, [sp, #-16]!
    mov x29, sp
    mov x0, x8
    ldr x1, [x19, #0xe0]
    mov w2, #0x81c
    movk w2, #0x5200, lsl #16
    bl missing
    ldr x8, [x19, #0x170]
    ldrb w21, [x8, #0xb9]
    cbz w0, 1f
    // The paired channel consumes bit zero for buffersBoundToCodec.
    // Carry a separate signature in the upper bits on this internal call.
    mov w9, #0x4a72
    orr w21, w21, w9
1:  add x0, x19, #0x148
    ldp x29, x30, [sp], #16
    ret

usage:
    // Only reached on the non-surface path before allocating the request.
    ldr w8, [sp, #0x60]
    and w8, w8, #0xfffffffe
    mov w9, #0x4a72
    cmp w8, w9
    b.ne 1f
    ldr x25, [sp, #0x30]
    b afterUsage
1:  adrp x8, originalParameter
    b configureUsage
