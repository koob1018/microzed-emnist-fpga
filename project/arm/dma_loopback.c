#include <stdint.h>
#include <stdio.h>
#include <stddef.h>

#define DMA_BASE 0x40400000U
#define LIMIT 65536U
#define CAPACITY (LIMIT+128U)
static volatile uint8_t tx[CAPACITY] __attribute__((aligned(64)));
static volatile uint8_t rx[CAPACITY] __attribute__((aligned(64)));
static inline uint32_t readreg(uint32_t offset) {return *(volatile uint32_t*)(DMA_BASE+offset);}
static inline void writereg(uint32_t offset,uint32_t value) {
    *(volatile uint32_t*)(DMA_BASE+offset)=value;
    __asm__ volatile("dsb sy" ::: "memory");
}
static int reset_dma(void) {
    writereg(0,4);
    for(unsigned i=0;i<2000000;++i) {
        if(!(readreg(0)&4)) {
            writereg(0x04,0x7000);writereg(0x34,0x7000);
            writereg(0,1);writereg(0x30,1);
            return 0;
        }
    }
    printf("FAIL,reset_timeout\n");return 1;
}
static uint8_t pattern(unsigned i,unsigned test) {
    if(test%4==0)return 0;
    if(test%4==1)return 255;
    if(test%4==2)return (uint8_t)(i^(i>>8)^test);
    uint32_t x=(i+1)*0x9e3779b9U+test*0x85ebca6bU;
    x^=x>>16;x*=0x7feb352dU;x^=x>>15;
    return (uint8_t)x;
}
// Software rejects invalid sizes before touching DMA LENGTH.
static int transfer(unsigned bytes,unsigned offset,unsigned test,int delayed_rx) {
    if(!bytes || bytes>LIMIT || offset>3) return 2;
    unsigned begin=64+offset;
    for(unsigned i=0;i<CAPACITY;++i) {tx[i]=0x5a;rx[i]=0xa5;}
    for(unsigned i=0;i<bytes;++i) tx[begin+i]=pattern(i,test);
    __asm__ volatile("dsb sy" ::: "memory");
    writereg(0x04,0x7000);writereg(0x34,0x7000);
    writereg(0x18,(uint32_t)(uintptr_t)&tx[begin]);
    writereg(0x48,(uint32_t)(uintptr_t)&rx[begin]);
    if(delayed_rx) {
        writereg(0x28,bytes);
        for(volatile unsigned i=0;i<200000;++i) {}
        uint32_t status=readreg(0x04);
        if(status&(0x1000|0x770)) {
            printf("FAIL,backpressure,mm2s=%08lx\n",(unsigned long)status);return 3;
        }
        printf("BACKPRESSURE_OBSERVED,test=%u,mm2s=%08lx\n",test,(unsigned long)status);
        writereg(0x58,bytes);
    } else {
        writereg(0x58,bytes); // Arm receiver before starting the sender.
        writereg(0x28,bytes);
    }
    uint32_t send=0,receive=0;unsigned i;
    for(i=0;i<5000000;++i) {
        send=readreg(0x04);receive=readreg(0x34);
        if((send|receive)&0x770) break;
        if((send&receive)&0x1000) break;
    }
    if(i==5000000 || ((send|receive)&0x770) || !((send&receive)&0x1000)) {
        printf("FAIL,dma_status,test=%u,tx=%08lx,rx=%08lx\n",test,(unsigned long)send,(unsigned long)receive);return 4;
    }
    __asm__ volatile("dsb sy" ::: "memory");
    if(readreg(0x58)!=bytes) {printf("FAIL,length\n");return 5;}
    uint32_t checksum=2166136261U;
    for(i=0;i<CAPACITY;++i) {
        int inside=i>=begin && i<begin+bytes;
        uint8_t expected=inside?pattern(i-begin,test):0xa5;
        if(rx[i]!=expected || tx[i]!=(inside?expected:0x5a)) {
            printf("FAIL,data_or_guard,test=%u,index=%u,rx=%u,expected=%u\n",test,i,rx[i],expected);return 6;
        }
        if(inside)checksum=(checksum^rx[i])*16777619U;
    }
    printf("CASE_PASS,%u,%u,%u,%d,%08lx\n",test,bytes,offset,delayed_rx,(unsigned long)checksum);
    return 0;
}
int arm_main(void) {
    setvbuf(stdout,NULL,_IONBF,0);
    printf("PART4_DMA_START\n");
    uint32_t sctlr;__asm__ volatile("mrc p15, 0, %0, c1, c0, 0":"=r"(sctlr));
    printf("SCTLR=%08lx,TX=%08lx,RX=%08lx\n",(unsigned long)sctlr,(unsigned long)(uintptr_t)tx,(unsigned long)(uintptr_t)rx);
    if(sctlr&5U) {printf("FAIL,requires_mmu_and_dcache_off\n");return 10;}
    if(*(volatile uint32_t*)0xe000a068U!=0x34444d41U || *(volatile uint32_t*)0xe000a06cU!=0x50415254U) {
        printf("FAIL,wrong_bitstream\n");return 11;
    }
    printf("PL_SIGNATURE_PASS\n");
    if(reset_dma())return 12;
    if(transfer(0,0,0,0)!=2 || transfer(LIMIT+1,0,0,0)!=2) return 13;
    printf("INVALID_LENGTH_REJECTED\n");
    const unsigned sizes[]={1,2,3,4,7,31,64,255,784,3136,4608,6272,28224,65536};
    unsigned cases=0,total=0;
    for(unsigned round=0;round<4;++round) {
        if(round==2) {if(reset_dma())return 14;printf("RESET_RECOVERY_PASS\n");}
        for(unsigned j=0;j<sizeof(sizes)/sizeof(sizes[0]);++j) {
            int delay=(sizes[j]==65536 && (round&1));
            if(transfer(sizes[j],round,cases,delay))return 15;
            total+=sizes[j];++cases;
        }
    }
    writereg(0,0);writereg(0x30,0);
    printf("PART4_DMA_PASS,cases=%u,bytes=%u\n",cases,total);
    return 0;
}
