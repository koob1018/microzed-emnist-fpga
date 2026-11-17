# Third-party notices

- `project/boards/microzed_7020/1.4/`: Avnet MicroZed board definitions. Original copyright and Apache-2.0 notice are retained in that directory's `LICENSE` and source files.
- TensorFlow Lite Micro, FlatBuffers, the EMNIST model, course wrappers and image headers are external local dependencies. They are not included in this repository. Preserve and follow their supplied notices when obtaining them separately.
- `project/scripts/part6/overlay.py` generates a modified copy of the locally supplied TFLM convolution header during the build. The generated file retains the original TensorFlow copyright and Apache-2.0 header and remains in the ignored build directory.
- `microzed/scripts/serial_tool.py`, `bit_to_pcap.py` and `microzed/src/cache_sync.S` are the project's existing board-loader support sources, also related to the author's separate MicroZed USB Loader project.
- Logs and reports document the original experiments. Machine-specific workspace paths in the selected logs have been replaced with `<original-workspace>`; numerical results have not been changed.

This file does not grant a license to course materials or override upstream licenses.
