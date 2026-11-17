MicroZed ARM-only EMNIST using factory U-Boot and USB-UART
=======================================================
Verified on 2026-11-06: XC7Z020 / COM3 / factory U-Boot 2013.01-dirty.
Uploaded 167020 bytes, CRC32 3fd5a81e. Original input_0 inference completed,
all 36 printed scores matched the independent host reference to console
precision (max absolute error 0.0000005), and U-Boot reported return code 0.
This is a single-sample board deployment test, not a full-dataset board test.

Build (from fpga workspace):
  python project/scripts/build_arm_emnist.py
Load and verify (CP2104 USB-UART must be enumerated):
  python project/scripts/run_arm_emnist.py
  python project/scripts/run_arm_emnist.py --port COM3

This adapter compiles the unchanged course run_nn.hh, model_data.hh,
test_setup_info.h and TFLM sources for Cortex-A9 ARM, software floating point.
The course's default input_0 is used. This does not build/configure PL or write QSPI.

The raw image is linked at 0x10000000. U-Boot initializes DDR and UART1.
start.S supplies an independent stack, BSS clearing, C++ initialization, and
exception diagnostics. Saved U-Boot stack/control/vector state is restored
on normal return. port.c supplies UART1 output and minimal newlib syscalls.
The adapter uses conservative byte-copy routines for the old boot environment.
No board DDR/clock reinitialization or FPGA loading is performed.

Memory reservation (all below the existing loader's upper limit 0x1f000000):
  code/data/BSS: begins 0x10000000
  heap: after BSS, bounded below 0x10d00000
  stack: 0x10e00000..0x10f00000 (1 MiB)
  exception stack: top at 0x11000000, above the normal stack
Do not load other buffers into this reservation while running the app.

The runner verifies transfer CRC32, launches via U-Boot go, requires normal
return, and compares all 36 printed scores with the independently verified
host reference (tolerance 0.000005 for six-decimal console printing).
The correct reproduction of input_0 predicts class 1 although its label is 18;
this is the already diagnosed model misclassification, not a deployment failure.

Build artifacts: ../build/arm-emnist/emnist.elf and emnist.bin.
An ELF alone is not directly executable by this old U-Boot; the matched raw
image and custom entry/startup are what make this particular application work.
This is not yet a general loader for arbitrary Vitis projects.

Hardware-run status is recorded only after a successful run in:
  ../logs/arm-emnist-verification.json
Build success alone must not be reported as a board execution pass.
If the program reports ARM FAULT or hangs, press RST/SW2; allow factory Linux
to boot before retrying. Reset discards the downloaded application.
