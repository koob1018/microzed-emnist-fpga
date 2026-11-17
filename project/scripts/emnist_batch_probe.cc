// Diagnostic harness only. Course model, operators and input bytes are unchanged.
#include <cstdio>
#include <cstring>
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"
#include "model_data.hh"
#include "test_setup_info.h"

int main(int argc, char **argv) {
  if (argc != 2) return 10;
  FILE *file = fopen(argv[1], "rb");
  if (!file) return 11;
  const auto *model = tflite::GetModel(TFLITE_MODEL_NAME);
  tflite::MicroMutableOpResolver<OP_RESOLVER_SIZE> op_resolver;
  SETUP_OP_RESOLVER;
  alignas(16) static uint8_t arena[TENSOR_ARENA_SIZE_KB * 1024];
  tflite::MicroInterpreter interpreter(model, op_resolver, arena, sizeof(arena));
  if (interpreter.AllocateTensors() != kTfLiteOk) return 12;
  auto *input = interpreter.input(0);
  auto *output = interpreter.output(0);
  if (input->type != kTfLiteUInt8 || input->bytes != 784 ||
      output->type != kTfLiteFloat32 || output->bytes != 36*sizeof(float)) return 13;
  fprintf(stderr,"Input: uint8, bytes=%u, scale=%.10g, zero_point=%d; arena=%u\n",
          unsigned(input->bytes),input->params.scale,input->params.zero_point,unsigned(sizeof(arena)));
  for (int sample=0; sample<1000; ++sample) {
    if (fread(input->data.uint8,1,784,file)!=784) return 14;
    if (interpreter.Invoke()!=kTfLiteOk) return 15;
    printf("%d",sample);
    for (int j=0;j<36;++j) printf(",%.9g",output->data.f[j]);
    printf("\n");
  }
  fclose(file);
  return 0;
}
