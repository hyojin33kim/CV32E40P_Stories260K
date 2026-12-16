#include <stdint.h>
#define REG(o) (*(volatile uint32_t*)(0x30010000u+(o)))
#define DDR ((volatile uint32_t*)0x10000000u)
#define SRAM ((volatile uint32_t*)0x20000000u)
static volatile uint32_t irq_count,got_status,got_bytes,got_tag;
static void fail(uint32_t n){REG(0x40)=0xbad00000u|n;for(;;);}
void handle_irq(void){
 uint32_t cause;__asm__ volatile("csrr %0,mcause":"=r"(cause));
 if(cause!=0x80000010u)fail(1);
 if(!(REG(4)&2))fail(2);
 got_tag=REG(0x204);got_status=REG(0x208);got_bytes=REG(0x210);
 REG(0)=2; // consume held CQ only after reading it
 irq_count++;
}
static void region(uint32_t slot,uint32_t hi,uint32_t size){
 REG(0x20)=(slot<<1)|0x30;REG(0x24)=0;REG(0x28)=hi;REG(0x2c)=size;REG(0x30)=0;REG(0)=8;
}
static void submit(uint32_t tag,uint64_t src,uint64_t dst,uint32_t n){
 while(!(REG(4)&1));
 for(unsigned i=0;i<48;i++)REG(0x100+4*i)=0;
 REG(0x100)=0x31415344; // same descriptor magic as R0 contract
 REG(0x104)=0x00010001;
 REG(0x108)=REG(8);REG(0x10c)=tag;
 REG(0x118)=(uint32_t)src;REG(0x11c)=src>>32;
 REG(0x138)=(uint32_t)dst;REG(0x13c)=dst>>32;
 REG(0x188)=n;
 uint32_t before=irq_count;REG(0)=1;
 for(unsigned wait=0;irq_count==before;wait++)if(wait==4096)fail(10);
 if(got_tag!=tag)fail(3);
}
int main(void){
 irq_count=0;got_status=0;got_bytes=0;got_tag=0;
 uint32_t warm=REG(0x10);if(warm&&!REG(0x14))fail(11);REG(0x44)=(warm<<8)|1; // boot progresses before DDR ready
 while(!(REG(4)&8));
 region(0,1,0x08010000); // include adjacent invalid DDR area for real DECERR
 region(1,4,0x60000);
 REG(0xc)=1;
 __asm__ volatile("li t0,0x10000; csrw mie,t0; csrsi mstatus,8":::"t0","memory");
 for(unsigned i=0;i<128;i++){DDR[i]=0x12340000u+i;SRAM[i]=0xa5a50000u+i;DDR[1024+i]=0xbeef0000u+i;}
 submit(1,0x100000000ull,0x400000000ull,512);
 if(got_status||got_bytes!=512)fail(4);
 submit(2,0x400000000ull,0x100001000ull,512);
 if(got_status||got_bytes!=512)fail(5);
 for(unsigned i=0;i<128;i++)if(DDR[1024+i]!=DDR[i])fail(6);
 submit(3,0x108000000ull,0x400000400ull,16);
 if(got_status!=2||got_bytes!=0)fail(7);
 uint32_t epoch=REG(8);REG(0)=4;while(REG(8)==epoch);
 submit(1,0x100000080ull,0x400000400ull,32);
 if(got_status||got_bytes!=32||irq_count!=4)fail(8);
 if(SRAM[0x100]!=DDR[32])fail(9);
 REG(0x44)=(warm<<8)|2;REG(0x40)=0x600d0088u^warm;
 for(;;);
}
