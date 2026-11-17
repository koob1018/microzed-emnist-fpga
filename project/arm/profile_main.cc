#include <cstdio>
#include <cstring>
#include <cstdint>
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"
#include "tensorflow/lite/micro/micro_profiler_interface.h"
#include "model_data.hh"
#include "test_setup_info.h"
namespace sample1 {
#include "inputs/input_1.h"
}
namespace sample2 {
#include "inputs/input_2.h"
}
namespace sample3 {
#include "inputs/input_3.h"
}
namespace sample4 {
#include "inputs/input_4.h"
}

// PMCR.D divides PMCCNTR by 64; individual measurements must be < 2^32 ticks.
// No UART output occurs between the start and end of an Invoke measurement.
static uint32_t ticks() {
  uint32_t value;
  asm volatile("isb\n mrc p15, 0, %0, c9, c13, 0" : "=r"(value) :: "memory");
  return value;
}
struct Counter {
  uint32_t old_control, old_enable;
  Counter() {
    asm volatile("mrc p15, 0, %0, c9, c12, 0" : "=r"(old_control));
    asm volatile("mrc p15, 0, %0, c9, c12, 1" : "=r"(old_enable));
    uint32_t control=(old_control | 9U) & ~6U, enable=0x80000000U;
    asm volatile("mcr p15, 0, %0, c9, c12, 0\n mcr p15, 0, %1, c9, c12, 1\n isb" :: "r"(control), "r"(enable) : "memory");
  }
  ~Counter() {
    uint32_t disable=0x80000000U & ~old_enable;
    asm volatile("mcr p15, 0, %0, c9, c12, 2\n mcr p15, 0, %1, c9, c12, 0\n isb" :: "r"(disable), "r"(old_control) : "memory");
  }
};
class LayerProfiler : public tflite::MicroProfilerInterface {
 public:
  bool enabled=false, overflow=false;
  uint32_t count=0, starts[128], durations[128];
  const char* names[128];
  uint32_t BeginEvent(const char* tag) override {
    if (!enabled) return 0xffffffffU;
    if (count>=128) { overflow=true; return 0xffffffffU; }
    const uint32_t id=count++;
    names[id]=tag; starts[id]=ticks(); return id;
  }
  void EndEvent(uint32_t id) override {
    if (id!=0xffffffffU) durations[id]=ticks()-starts[id];
  }
};
static void shape(const flatbuffers::Vector<int32_t>* dims) {
  for (unsigned i=0;i<dims->size();++i) printf("%s%d",i?"x":"",dims->Get(i));
}
extern "C" int arm_main() {
  setvbuf(stdout,nullptr,_IONBF,0);
  printf("PROFILE_START,version=1,divider=64\n");
  uint32_t sctlr;
  asm volatile("mrc p15, 0, %0, c1, c0, 0":"=r"(sctlr));
  printf("CONFIG,SCTLR=%08lx,ARM_PLL=%08lx,ARM_CLK=%08lx\n",
         (unsigned long)sctlr, (unsigned long)*(volatile uint32_t*)0xf8000100U,
         (unsigned long)*(volatile uint32_t*)0xf8000120U);
  Counter counter;
  uint32_t t0=ticks();
  for (volatile unsigned i=0;i<10000;++i) {}
  printf("TIMER_CHECK,%lu\n",(unsigned long)(ticks()-t0));
  uint32_t overhead=0xffffffffU;
  for (int i=0;i<100;++i) {uint32_t a=ticks(),b=ticks();if(b-a<overhead)overhead=b-a;}
  printf("TIMER_READ_MIN,%lu\n",(unsigned long)overhead);
  const auto* model=tflite::GetModel(TFLITE_MODEL_NAME);
  const auto* graph=model->subgraphs()->Get(0);
  for(unsigned i=0;i<graph->operators()->size();++i) {
    const auto* op=graph->operators()->Get(i);
    const auto code=model->operator_codes()->Get(op->opcode_index())->builtin_code();
    printf("MODEL,%u,%s",i,tflite::EnumNameBuiltinOperator(code));
    for (int side=0;side<2;++side) {
      const auto* ids=side?op->outputs():op->inputs();
      printf(",");
      for(unsigned j=0;j<ids->size();++j) {
        if(j) printf(";");
        if(ids->Get(j)<0) {printf("none");continue;}
        const auto* tensor=graph->tensors()->Get(ids->Get(j));
        printf("%s:",tflite::EnumNameTensorType(tensor->type()));shape(tensor->shape());
      }
    }
    printf("\n");
  }
  tflite::MicroMutableOpResolver<OP_RESOLVER_SIZE> op_resolver;
  SETUP_OP_RESOLVER;
  alignas(16) static uint8_t arena[TENSOR_ARENA_SIZE_KB*1024];
  LayerProfiler profiler;
  tflite::MicroInterpreter interpreter(model,op_resolver,arena,sizeof(arena),nullptr,&profiler);
  if(interpreter.AllocateTensors()!=kTfLiteOk) return 10;
  auto* input=interpreter.input(0);auto* output=interpreter.output(0);
  if(input->bytes!=784 || output->type!=kTfLiteFloat32 || output->bytes!=36*4) return 11;
  const void* samples[]={input_data,sample1::input_data,sample2::input_data,sample3::input_data,sample4::input_data};
  for(int sample=0;sample<5;++sample) {
    memcpy(input->data.data,samples[sample],784);
    profiler.enabled=false;
    if(interpreter.Invoke()!=kTfLiteOk) return 12; // Warm-up, not reported.
    for(int repeat=0;repeat<4;++repeat) {
      // TFLM can reuse the input arena storage for intermediate tensors.
      // Restore the image before EVERY invocation, outside the timed section.
      memcpy(input->data.data,samples[sample],784);
      profiler.enabled=repeat!=0;profiler.count=0;profiler.overflow=false;
      const uint32_t start=ticks();
      const auto status=interpreter.Invoke();
      const uint32_t elapsed=ticks()-start;
      if(status!=kTfLiteOk || profiler.overflow) return 13;
      if(repeat && profiler.count!=graph->operators()->size()) return 14;
      printf("TOTAL,%d,%d,%lu\n",sample,repeat,(unsigned long)elapsed);
      for(uint32_t i=0;i<profiler.count;++i)
        printf("LAYER,%d,%d,%lu,%s,%lu\n",sample,repeat,(unsigned long)i,profiler.names[i],(unsigned long)profiler.durations[i]);
      for(int i=0;i<36;++i)
        printf("SCORE,%d,%d,%d,%.9g\n",sample,repeat,i,(double)output->data.f[i]);
    }
  }
  printf("PROFILE_PASS\n");
  return 0;
}
