# Executed by build_arm_emnist.py; isolate the hook from the course source.
relative=Path('tensorflow/lite/micro/kernels/internal/reference/integer_ops/conv.h')
original=(tflm/relative).read_text()
begin=original.index('inline void ConvPerChannel(')
body=original.index('  // Get parameters.',begin)
signature=original[begin:body]
patched=original[:begin]+original[begin:].replace('inline void ConvPerChannel(', 'inline void CpuConvPerChannel(',1)
marker='// Fixed-point per-channel-quantization convolution reference kernel.\n// 16-bit data'
args='params, output_multiplier, output_shift, input_shape, input_data, filter_shape, filter_data, bias_shape, bias_data, output_shape, output_data'
declaration=signature.replace('inline void ConvPerChannel','bool Part6Conv').replace(' {\n',';\n')
wrapper=declaration+signature+'  if (Part6Conv('+args+')) return;\n  CpuConvPerChannel('+args+');\n}\n\n'
assert marker in patched
patched=patched.replace(marker,wrapper+marker,1)
dest=out/'overlay'/relative;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(patched)
