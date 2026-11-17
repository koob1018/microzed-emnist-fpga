#include <stdint.h>
#include <stdio.h>
#include <stddef.h>
#include "cases.h"
#define TX_CAP (4+196*144+64*144+32)
#define RX_CAP (196*64+32)
static volatile uint32_t tx[TX_CAP] __attribute__((aligned(64)));
static volatile uint32_t rx[RX_CAP] __attribute__((aligned(64)));
static uint32_t rd(unsigned off){return *(volatile uint32_t*)(0x40400000U+off);}
static void wr(unsigned off,uint32_t value){*(volatile uint32_t*)(0x40400000U+off)=value;__asm__ volatile("dsb sy":::"memory");}
static uint32_t ticks(void){uint32_t v;__asm__ volatile("isb\n mrc p15,0,%0,c9,c13,0":"=r"(v)::"memory");return v;}
static int reset_dma(void){
    wr(0,4);
    for(unsigned i=0;i<2000000;++i)if(!(rd(0)&4)){wr(4,0x7000);wr(0x34,0x7000);wr(0,1);wr(0x30,1);return 0;}
    printf("FAIL,reset_timeout\n");return 1;
}
static int32_t operand(unsigned j,unsigned seed,unsigned mode,int weight){
    if(mode==0)return weight?-128:-32768;
    if(mode==2 && !weight)return 0;
    if(mode==3)return j%2?(weight?-128:-32768):(weight?127:32767);
    return (int32_t)((j*(weight?53:37)+seed*(weight?7:11))%(weight?256:511))-(weight?128:255);
}
static uint32_t hashword(uint32_t h,uint32_t w){for(unsigned s=0;s<32;s+=8)h=(h^((w>>s)&255))*16777619U;return h;}
static int run_case(unsigned id){
    struct test_case c=cases[id];unsigned words=0,outputs=c.kind?1:c.m*c.n;
    for(unsigned i=0;i<TX_CAP;++i)tx[i]=0x5a5a5a5aU;
    for(unsigned i=0;i<RX_CAP;++i)rx[i]=0xa5a5a5a5U;
    volatile uint32_t* packet=tx+16;
    if(c.kind==1){packet[words++]=0;packet[words++]=0xdeadbeef;}
    else if(c.kind==2){packet[words++]=0x4d415435;packet[words++]=197;}
    else if(c.kind==3){packet[words++]=0x4d415435;packet[words++]=1;packet[words++]=1;packet[words++]=1;packet[words++]=0;}
    else {
        if(!c.m||c.m>196||!c.k||c.k>144||!c.n||c.n>64)return 1;
        packet[words++]=0x4d415435;packet[words++]=c.m;packet[words++]=c.k;packet[words++]=c.n;
        for(unsigned i=0;i<c.m*c.k;++i)packet[words++]=(uint32_t)operand(i,id,c.mode,0);
        for(unsigned i=0;i<c.n*c.k;++i)packet[words++]=(uint32_t)operand(i,id,c.mode,1);
    }
    uint32_t input_hash=2166136261U;for(unsigned i=0;i<words;++i)input_hash=hashword(input_hash,packet[i]);
    __asm__ volatile("dsb sy":::"memory");
    wr(4,0x7000);wr(0x34,0x7000);
    wr(0x18,(uint32_t)(uintptr_t)packet);wr(0x48,(uint32_t)(uintptr_t)(rx+16));
    uint32_t started=ticks();
    if(id==7){
        wr(0x28,words*4);
        for(volatile unsigned i=0;i<2000000;++i){}
        if((rd(4)|rd(0x34))&0x770){printf("FAIL,delayed_rx\n");return 2;}
        printf("DELAYED_RX_TEST\n");wr(0x58,outputs*4);
    }else{wr(0x58,outputs*4);wr(0x28,words*4);}
    unsigned poll;uint32_t send=0,receive=0;
    for(poll=0;poll<5000000;++poll){send=rd(4);receive=rd(0x34);if((send|receive)&0x770)break;if((send&receive)&0x1000)break;}
    uint32_t elapsed=ticks()-started;
    if(poll==5000000 || (send|receive)&0x770 || !((send&receive)&0x1000)){
        printf("FAIL,dma,%u,%08lx,%08lx\n",id,(unsigned long)send,(unsigned long)receive);return 3;
    }
    __asm__ volatile("dsb sy":::"memory");
    if(rd(0x58)!=outputs*4){printf("FAIL,output_length\n");return 4;}
    uint32_t hash=2166136261U;
    for(unsigned i=0;i<outputs;++i){
        int64_t expected=0;
        if(c.kind)expected=0xbad00001U;
        else for(unsigned q=0;q<c.k;++q)
            expected+=(int64_t)operand((i/c.n)*c.k+q,id,c.mode,0)*operand((i%c.n)*c.k+q,id,c.mode,1);
        if(rx[16+i]!=(uint32_t)expected){printf("FAIL,result,%u,%u,%08lx,%08lx\n",id,i,(unsigned long)rx[16+i],(unsigned long)(uint32_t)expected);return 5;}
        hash=hashword(hash,rx[16+i]);
    }
    for(unsigned i=0;i<RX_CAP;++i)if((i<16 || i>=16+outputs)&&rx[i]!=0xa5a5a5a5U){printf("FAIL,rx_guard\n");return 6;}
    for(unsigned i=0;i<TX_CAP;++i)if((i<16 || i>=16+words)&&tx[i]!=0x5a5a5a5aU){printf("FAIL,tx_guard\n");return 7;}
    uint32_t after=2166136261U;for(unsigned i=0;i<words;++i)after=hashword(after,packet[i]);
    if(after!=input_hash){printf("FAIL,source_modified\n");return 8;}
    printf("MAT_CASE_PASS,%u,%u,%u,%u,%u,%u,%08lx,%lu\n",id,c.m,c.k,c.n,c.kind,outputs,(unsigned long)hash,(unsigned long)elapsed);
    return 0;
}
int arm_main(void){
    setvbuf(stdout,NULL,_IONBF,0);printf("PART5_MATMUL_START\n");
    uint32_t sctlr;__asm__ volatile("mrc p15,0,%0,c1,c0,0":"=r"(sctlr));
    if(sctlr&5){printf("FAIL,requires_mmu_dcache_off\n");return 10;}
    if(*(volatile uint32_t*)0xe000a068!=0x354d4143U || *(volatile uint32_t*)0xe000a06c!=0x50415254U){printf("FAIL,wrong_bitstream\n");return 11;}
    printf("PL_SIGNATURE_PASS\n");if(reset_dma())return 12;
    uint32_t oldctrl,oldenable;
    __asm__ volatile("mrc p15,0,%0,c9,c12,0":"=r"(oldctrl));
    __asm__ volatile("mrc p15,0,%0,c9,c12,1":"=r"(oldenable));
    uint32_t ctrl=(oldctrl|9U)&~6U,enable=0x80000000U;
    __asm__ volatile("mcr p15,0,%0,c9,c12,0\n mcr p15,0,%1,c9,c12,1\n isb"::"r"(ctrl),"r"(enable):"memory");
    int result=0;unsigned count=sizeof(cases)/sizeof(cases[0]);
    for(unsigned i=0;i<count;++i){if(i==6){if(reset_dma()){result=13;break;}printf("DMA_RESET_RECOVERY\n");}if(run_case(i)){result=14;break;}}
    wr(0,0);wr(0x30,0);
    uint32_t disable=0x80000000U&~oldenable;
    __asm__ volatile("mcr p15,0,%0,c9,c12,2\n mcr p15,0,%1,c9,c12,0\n isb"::"r"(disable),"r"(oldctrl):"memory");
    if(!result)printf("PART5_MATMUL_PASS,cases=%u\n",count);
    return result;
}
