# MicroZed EMNIST FPGA accelerator


Run the standalone JTAG demo with `python project/scripts/part6/course_jtag.py demo` after building with `--demo`. See the [course demonstration and measurements](project/COURSE_DEMO.md).

A working ARM + FPGA inference project for the MicroZed XC7Z020. A signed matrix MAC core accelerates the second regular convolution in the supplied EMNIST network. The ARM runs the remaining TensorFlow Lite Micro operators and handles bias, per-channel integer requantization and activation clipping.

## Verified results

Measured on hardware on 2026-11-16, using factory U-Boot and USB-UART:

| Check | Result |
| --- | --- |
| Full-network inputs | 10 real EMNIST samples, CPU and hybrid paths |
| Intermediate INT8 values compared | 62,720, all equal |
| Final scores checked against host reference | 720, maximum error 0 |
| Mean CPU-only Invoke | 2,329.168 ms |
| Mean ARM + FPGA Invoke | 516.434 ms |
| Whole-network speedup | 4.51× |
| PL clock | 100 MHz, timing met |
| Design resources | 3,189 LUTs, 3,953 registers, 23 BRAM tiles, 1 DSP |

MMU and D-cache were disabled; I-cache was enabled. These are measurements against this specific ARM baseline, not an optimized CPU implementation. Timings include packing, DMA, postprocessing and validation overhead, but exclude input copying and serial printing. Correctness means equivalence to the original model, not 100% classification accuracy. The full 1,000-image dataset was not rerun on the board in Part 6.

See [Part 6 report](project/PART6_RESULTS.txt), [machine-readable results](project/logs/part6/results.json) and [board transcript](project/logs/part6/session.txt).

## Architecture

```text
ARM TFLM -> im2col + input zero-point correction
         -> AXI DMA MM2S -> FIFO -> FPGA signed MAC -> AXI DMA S2MM
         -> ARM bias + per-channel requantization + activation clipping
         -> remaining TFLM operators -> 36 output scores
```

The target convolution maps to a 196×144 by 144×32 matrix multiplication. The core accepts signed INT16 activations and INT8 weights and returns INT32 accumulators. Other network layers stay on the ARM. The exact TFLM fixed-point rounding helper is reused.

## Repository layout

- `project/rtl/`: AXI-Stream MAC core and randomized-backpressure testbench.
- `project/arm/`: Cortex-A9 startup, UART/newlib port, DMA tests and inference integration.
- `project/scripts/part4/`: DMA loopback build and board validation.
- `project/scripts/part5/`: matrix oracle, RTL simulation, hardware build and board validation.
- `project/scripts/part6/`: isolated TFLM overlay, full-network runner and report generator.
- `project/boards/`: MicroZed board definitions with their original license.
- `project/logs/`: selected historical verification evidence, not live CI results.
- `microzed/`: minimal USB-UART loader support and instruction-cache helper source.

## Dependencies and setup

Tested with Windows, Python, AMD Vivado/Vitis 2025.2, the bundled Cortex-A9 GNU toolchain, a MicroZed XC7Z020 and its factory U-Boot 2013.01. Connect the board's USB-UART port; a JTAG cable is not used for this workflow. Close other serial terminals.

```powershell
python -m pip install -r requirements.txt
```

The course-provided model, input headers and TFLM source bundle are **not distributed here**. Obtain `project_dnns_cpp_code` through your authorized course materials and place the extracted contents so these paths exist:

```text
project/source/project_dnns_cpp_code/project_dnns_cpp_code/st_emnist_cnn/model_data.hh
project/source/project_dnns_cpp_code/project_dnns_cpp_code/st_emnist_cnn/inputs/input_0.h
project/source/project_dnns_cpp_code/project_dnns_cpp_code/tflite-micro/tensorflow/lite/micro/
project/source/project_dnns_cpp_code/project_dnns_cpp_code/tflite-micro/tensorflow/lite/micro/tools/make/downloads/flatbuffers/include/
```

The tested `.tflite` model SHA-256 is `ab692fae141d25b0decb97713e0cc413e26697739e34cefebd273d00105c0aca`. Use the same bundle, including its downloaded FlatBuffers headers; substituting a different TFLM version is not validated. Model data, course slides, session downloads and other course attachments are excluded from Git.

Build scripts currently use `D:/software/AMD/2025.2`. If AMD is installed elsewhere, update the tool paths in `project/scripts/build_arm_emnist.py`, `project/scripts/part5/simulate.py`, and the Part 4/5 software build scripts. The helper below accepts `-AmdRoot`.

## Reproduce Part 6

Run from the repository root after installing the local course dependency:

```powershell
powershell -ExecutionPolicy Bypass -File microzed/scripts/build_cache_helper.ps1
python project/scripts/part5/vectors.py
python project/scripts/part5/simulate.py
& 'D:/software/AMD/2025.2/Vivado/bin/vivado.bat' -mode batch -source project/scripts/part5/build_hardware.tcl -log project/logs/part5-vivado.log -journal project/logs/part5-vivado.jou
python project/scripts/build_arm_emnist.py --part6
python project/scripts/part6/run_network.py
python project/scripts/part6/report.py
```

The board runner loads the FPGA and application into volatile memory, verifies transfer CRCs, checks the hardware signature, runs CPU/hybrid comparisons, and requires a normal return to U-Boot. It does not write flash. To reuse an already-loaded Part 5 FPGA image, add `--software-only`. Add `--port COM4` if automatic port detection is ambiguous. If an upload stalls and U-Boot stops responding, press the physical RST/SW2 button before retrying.

Historical results are included for inspection. A fresh simulation and hardware build are still required to reproduce the run; successful compilation alone does not prove an on-board pass. The runner invalidates the latest result before starting and records failures explicitly.

## Development stages

1. ARM bring-up and original-model execution.
2. Host reference checks and model diagnosis.
3. Per-operator profiling to identify the bottleneck.
4. ARM–FPGA DMA loopback: 56 passing cases.
5. Matrix core: simulation and board checks covering 22,500 outputs.
6. Real network integration with bias and quantization: full inference verified.

Reports: [Parts 1–3](project/PART1-3_RESULTS.txt), [Part 4](project/PART4_RESULTS.txt), [Part 5](project/PART5_RESULTS.txt), [Part 6](project/PART6_RESULTS.txt).

## Attribution and distribution

See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Third-party notices are retained. No repository-wide license has been selected for original project code. Course-provided dependencies remain local and retain their respective terms.
