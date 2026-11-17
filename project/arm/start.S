.syntax unified
.cpu cortex-a9
.arm
.section .text.entry,"ax"
.global entry
.type entry,%function
entry:
    push {r4-r11,lr}
    mov r8, sp
    mrs r10, cpsr
    cpsid if
    mrc p15, 0, r9, c1, c0, 0
    mrc p15, 0, r11, c12, c0, 0
    ldr sp, =__stack_top
    ldr r0, =vectors
    mcr p15, 0, r0, c12, c0, 0
    bic r0, r9, #2
    bic r0, r0, #0x2000
    mcr p15, 0, r0, c1, c0, 0
    isb
    ldr r0, =__bss_start
    ldr r1, =__bss_end
    mov r2, #0
1:  cmp r0, r1
    strlo r2, [r0], #4
    blo 1b
    bl __libc_init_array
    bl arm_main
    mcr p15, 0, r11, c12, c0, 0
    mcr p15, 0, r9, c1, c0, 0
    isb
    mov sp, r8
    msr cpsr_c, r10
    pop {r4-r11,pc}
.size entry,.-entry

.balign 32
vectors:
    b fault_reset
    b fault_undef
    b fault_svc
    b fault_prefetch
    b fault_data
    b fault_reserved
    b fault_irq
    b fault_fiq
.macro fault name, number
\name:
    mov r0, #\number
    mov r1, lr
    mrc p15, 0, r2, c5, c0, 0
    mrc p15, 0, r3, c6, c0, 0
    ldr sp, =__fault_stack_top
    b arm_fault
.endm
fault fault_reset, 0
fault fault_undef, 1
fault fault_svc, 2
fault fault_prefetch, 3
fault fault_data, 4
fault fault_reserved, 5
fault fault_irq, 6
fault fault_fiq, 7
.section .note.GNU-stack,"",%progbits
