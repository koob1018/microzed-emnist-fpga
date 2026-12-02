#include <cstdint>
#include <cstring>
#include "tensorflow/lite/micro/kernels/internal/reference/integer_ops/conv.h"
bool part6_enabled=false;
unsigned part6_calls=0,part6_errors=0,part6_compared=0;
static int8_t reference[6272];
static bool reference_valid=false;
bool check_reference=true, measure_stages=false;
unsigned pack_ticks=0, transfer_ticks=0, finish_ticks=0;
extern uint32_t ticks();
alignas(64) static volatile uint32_t tx[32836+32],rx[6272+32];
static uint32_t rd(unsigned o){return *(volatile uint32_t*)(0x40400000U+o);}
static void wr(unsigned o,uint32_t v){*(volatile uint32_t*)(0x40400000U+o)=v;asm volatile("dsb sy":::"memory");}
bool part6_dma_init(){
 uint32_t s;asm volatile("mrc p15,0,%0,c1,c0,0":"=r"(s));
 if(s&5 || *(volatile uint32_t*)0xe000a068!=0x354d4143 || *(volatile uint32_t*)0xe000a06c!=0x50415254)return false;
 wr(0,4);for(unsigned i=0;i<2000000;++i)if(!(rd(0)&4)){wr(4,0x7000);wr(0x34,0x7000);wr(0,1);wr(0x30,1);return true;}return false;
}
void part6_dma_stop(){wr(0,0);wr(0x30,0);}
namespace tflite { namespace micro { namespace reference_integer_ops {
bool Part6Conv(const ConvParams& p,const int32_t* mult,const int32_t* shift,
 const RuntimeShape& is,const int8_t* input,const RuntimeShape& fs,const int8_t* weights,
 const RuntimeShape& bs,const int32_t* bias,const RuntimeShape& os,int8_t* output){
 if(is.DimensionsCount()!=4 || fs.DimensionsCount()!=4 || os.DimensionsCount()!=4 ||
 is.Dims(0)!=1 || is.Dims(1)!=14 || is.Dims(2)!=14 || is.Dims(3)!=16 ||
 fs.Dims(0)!=32 || fs.Dims(1)!=3 || fs.Dims(2)!=3 || fs.Dims(3)!=16 ||
 os.Dims(0)!=1 || os.Dims(1)!=14 || os.Dims(2)!=14 || os.Dims(3)!=32)return false;
 if(!part6_enabled && !check_reference) return false;
 if(!part6_enabled){CpuConvPerChannel(p,mult,shift,is,input,fs,weights,bs,bias,os,output);memcpy(reference,output,6272);reference_valid=true;return true;}
 ++part6_calls;
 if(check_reference && !reference_valid){++part6_errors;return false;}
 unsigned start = measure_stages ? ticks() : 0;
 if(check_reference) for(unsigned i=0;i<32868;++i)tx[i]=0x5a5a5a5a;
 if(check_reference) for(unsigned i=0;i<6304;++i)rx[i]=0xa5a5a5a5;
 auto packet=tx+16;unsigned count=0;
 packet[count++]=0x4d415435;packet[count++]=196;packet[count++]=144;packet[count++]=32;
 for(int y=0;y<14;++y)for(int x=0;x<14;++x)for(int fy=0;fy<3;++fy)for(int fx=0;fx<3;++fx)for(int c=0;c<16;++c){
  int iy=y*p.stride_height-p.padding_values.height+fy*p.dilation_height_factor;
  int ix=x*p.stride_width-p.padding_values.width+fx*p.dilation_width_factor;
  int v=(iy>=0&&iy<14&&ix>=0&&ix<14)?input[(iy*14+ix)*16+c]+p.input_offset:0;
  packet[count++]=(uint32_t)v;
 }
 for(int i=0;i<4608;++i)packet[count++]=(uint32_t)(int32_t)weights[i];
 uint32_t before=0;if(check_reference) for(unsigned i=0;i<count;++i)before=before*16777619U^packet[i];
 if(measure_stages){unsigned now=ticks();pack_ticks+=now-start;start=now;}
 wr(4,0x7000);wr(0x34,0x7000);wr(0x18,(uint32_t)(uintptr_t)packet);wr(0x48,(uint32_t)(uintptr_t)(rx+16));
 wr(0x58,6272*4);wr(0x28,count*4);
 unsigned poll;uint32_t a=0,b=0;
 for(poll=0;poll<5000000;++poll){a=rd(4);b=rd(0x34);if((a|b)&0x770 || (a&b&0x1000))break;}
 asm volatile("dsb sy":::"memory");
 if(poll==5000000 || ((a|b)&0x770) || !(a&b&0x1000) || rd(0x58)!=6272*4){++part6_errors;return false;}
 if(measure_stages){unsigned now=ticks();transfer_ticks+=now-start;start=now;}
 if(check_reference){
 uint32_t after=0;for(unsigned i=0;i<count;++i)after=after*16777619U^packet[i];
 if(before!=after)++part6_errors;
 for(unsigned i=0;i<16;++i)if(tx[i]!=0x5a5a5a5a || tx[16+count+i]!=0x5a5a5a5a || rx[i]!=0xa5a5a5a5 || rx[6288+i]!=0xa5a5a5a5)++part6_errors;
 }
 for(int i=0;i<6272;++i){int c=i%32;int32_t acc=(int32_t)rx[16+i];
  if(bias)acc+=bias[c];
  acc=MultiplyByQuantizedMultiplier(acc,mult[c],shift[c]);acc+=p.output_offset;
  acc=std::max(acc,p.quantized_activation_min);acc=std::min(acc,p.quantized_activation_max);output[i]=(int8_t)acc;
  if(check_reference && output[i]!=reference[i])++part6_errors;
 }
 if(check_reference) part6_compared+=6272;
 if(measure_stages) finish_ticks+=ticks()-start;
 return true;
}
}}}
