ENTRY(entry)
MEMORY { ram (rwx) : ORIGIN = 0x10000000, LENGTH = 16M }
SECTIONS {
 .text : { KEEP(*(.text.entry)) *(.text*) } >ram
 .rodata : { *(.rodata*) } >ram
 .ARM.extab : { *(.ARM.extab*) } >ram
 .ARM.exidx : { __exidx_start = .; *(.ARM.exidx*) __exidx_end = .; } >ram
 .preinit_array : { __preinit_array_start = .; KEEP(*(.preinit_array*)) __preinit_array_end = .; } >ram
 .init_array : { __init_array_start = .; KEEP(*(SORT(.init_array.*))) KEEP(*(.init_array)) __init_array_end = .; } >ram
 .fini_array : { __fini_array_start = .; KEEP(*(.fini_array*)) __fini_array_end = .; } >ram
 .data : { *(.data*) } >ram
 .bss (NOLOAD) : { . = ALIGN(16); __bss_start = .; *(.bss*) *(COMMON) . = ALIGN(16); __bss_end = .; } >ram
 __heap_start = ALIGN(16);
 __heap_end = 0x10d00000;
 __stack_bottom = 0x10e00000;
 __stack_top = 0x10f00000;
 __fault_stack_top = 0x11000000;
 ASSERT(__heap_start < __heap_end, "Program exceeds reserved RAM")
 /DISCARD/ : { *(.comment*) }
}
