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
namespace sample5 {
#include "inputs/input_5.h"
}
namespace sample6 {
#include "inputs/input_6.h"
}
namespace sample7 {
#include "inputs/input_7.h"
}
namespace sample8 {
#include "inputs/input_8.h"
}
namespace sample9 {
#include "inputs/input_9.h"
}

extern bool part6_enabled;
extern unsigned part6_calls,part6_errors,part6_compared;
bool part6_dma_init();void part6_dma_stop();
extern "C" int arm_main(){
 setvbuf(stdout,nullptr,_IONBF,0);printf("PART6_START\n");
 if(!part6_dma_init()){printf("FAIL,DMA_INIT\n");return 10;}
 Counter counter;
 const auto* model=tflite::GetModel(TFLITE_MODEL_NAME);
 tflite::MicroMutableOpResolver<OP_RESOLVER_SIZE> op_resolver;SETUP_OP_RESOLVER;
 alignas(16) static uint8_t arena[TENSOR_ARENA_SIZE_KB*1024];
 tflite::MicroInterpreter interpreter(model,op_resolver,arena,sizeof(arena));
 if(interpreter.AllocateTensors()!=kTfLiteOk)return 11;
 auto* input=interpreter.input(0);auto* output=interpreter.output(0);
 if(input->bytes!=784 || output->type!=kTfLiteFloat32 || output->bytes!=144)return 12;
 const void* samples[]={input_data,sample1::input_data,sample2::input_data,sample3::input_data,sample4::input_data,sample5::input_data,sample6::input_data,sample7::input_data,sample8::input_data,sample9::input_data};
 float baseline[36];
 // Warm both paths; restore input before every Invoke because the arena aliases it.
 for(int mode=0;mode<2;++mode){part6_enabled=mode;memcpy(input->data.data,samples[0],784);if(interpreter.Invoke()!=kTfLiteOk)return 13;}
 if(part6_errors)return 14;
 part6_calls=part6_compared=0;
 for(int sample=0;sample<10;++sample)for(int mode=0;mode<2;++mode){
  part6_enabled=mode;memcpy(input->data.data,samples[sample],784);
  uint32_t start=ticks();auto status=interpreter.Invoke();uint32_t elapsed=ticks()-start;
  if(status!=kTfLiteOk || part6_errors){printf("FAIL,INVOKE,%d,%d,%u\n",sample,mode,part6_errors);part6_dma_stop();return 15;}
  if(!mode)memcpy(baseline,output->data.f,144);
  else if(memcmp(baseline,output->data.f,144)){printf("FAIL,SCORES\n");part6_dma_stop();return 16;}
  printf("TOTAL,%d,%d,%lu\n",sample,mode,(unsigned long)elapsed);
  for(int i=0;i<36;++i)printf("SCORE,%d,%d,%d,%.9g\n",sample,mode,i,(double)output->data.f[i]);
 }
 part6_dma_stop();
 if(part6_calls!=10 || part6_compared!=62720)return 17;
 printf("PART6_PASS,calls=%u,intermediate_values=%u,errors=%u\n",part6_calls,part6_compared,part6_errors);return 0;
}
