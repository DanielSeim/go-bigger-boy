/* SPDX-License-Identifier: GPL-3.0-or-later
 * Bounded research artifact helpers. No emulation or reference core logic. */
#ifndef GBB_GRAPHICS_CAPTURE_H
#define GBB_GRAPHICS_CAPTURE_H
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <inttypes.h>
#include <errno.h>
#define GRAPHICS_CLOCK_LIMIT UINT64_C(200000000)
#define GRAPHICS_MEMORY_SIZE (16384+160+64+64)
static const unsigned graphics_registers[]={0x40,0x41,0x42,0x43,0x44,0x45,0x46,0x47,0x48,0x49,0x4a,0x4b,0x4d,0x4f,0x68,0x6a};
/* This controlled-memory experiment qualifies ROM-only and MBC5 inputs;
 * RTC/sensor/other-controller startup requires its own explicit profile. */
static int graphics_rom_type(unsigned type) {return type==0||(type>=0x19&&type<=0x1e);}
static unsigned graphics_targets(const char* cursor,uint64_t targets[8]) {
    unsigned n=0;
    while(*cursor){
        if(*cursor<'0'||*cursor>'9'||n==8)return 0;
        char* end;errno=0;uint64_t v=strtoull(cursor,&end,10);
        if(errno||!v||v>GRAPHICS_CLOCK_LIMIT||(*end&&*end!=',')||(n&&v<=targets[n-1]))return 0;
        targets[n++]=v;if(!*end)break;cursor=end+1;if(!*cursor)return 0;
    }return n;
}
static uint64_t graphics_hash(const uint8_t* data,size_t n) {
    uint64_t h=UINT64_C(14695981039346656037);
    for(size_t i=0;i<n;++i){h^=data[i];h*=UINT64_C(1099511628211);}return h;
}
static FILE* graphics_file(const char* prefix,uint64_t target,const char* suffix) {
    char p[4096];int n=snprintf(p,sizeof(p),"%s-%" PRIu64 ".%s",prefix,target,suffix);
    if(n<0||(size_t)n>=sizeof(p))return NULL;
    return fopen(p,"wbx");
}
static int graphics_binary(const char* prefix,uint64_t target,const char* suffix,const void* data,size_t n) {
    FILE* f=graphics_file(prefix,target,suffix);if(!f)return 0;
    int ok=fwrite(data,1,n,f)==n;if(fclose(f))ok=0;return ok;
}
static int graphics_ppm(const char* prefix,uint64_t target,const uint32_t* pixels) {
    FILE* f=graphics_file(prefix,target,"ppm");if(!f)return 0;
    int ok=fprintf(f,"P6\n160 144\n255\n")>0;
    for(unsigned i=0;ok&&i<160*144;++i){
        uint8_t p[]={(uint8_t)(pixels[i]>>16),(uint8_t)(pixels[i]>>8),(uint8_t)pixels[i]};
        ok=fwrite(p,1,3,f)==3;
    }if(fclose(f))ok=0;return ok;
}
static void graphics_print(const char* core,uint64_t target,uint64_t clocks,uint64_t cpu,
        unsigned frames,unsigned pc,unsigned sp,unsigned af,unsigned bc,unsigned de,unsigned hl,
        unsigned physical_ly,unsigned dot,const uint8_t io[16],size_t state_n,uint64_t state_hash) {
    printf("{\"schema\":\"gbb-graphics-snapshot-v1\",\"qualification\":false,\"baseline_modified\":false,"
           "\"core\":\"%s\",\"model\":\"cgb-e\",\"anchor\":\"elapsed_8mhz_after_boot_unmap_pc_0100\","
           "\"target_8mhz\":%" PRIu64 ",\"clocks_8mhz\":%" PRIu64 ",\"cpu_t\":%" PRIu64
           ",\"completed_frames\":%u,\"pc\":%u,\"sp\":%u,\"af\":%u,\"bc\":%u,\"de\":%u,\"hl\":%u,"
           "\"physical_ly\":%u,\"dot\":%u,\"ppu_coordinates\":\"%s\",\"state_bytes\":%zu,\"state_fnv1a64\":%" PRIu64 ",\"io\":[",
           core,target,clocks,cpu,frames,pc,sp,af,bc,de,hl,physical_ly,dot,
           !strcmp(core,"gbb")?"instruction_end":"raw_reference_after_capture_sync",state_n,state_hash);
    for(unsigned i=0;i<16;++i)printf("%s%u",i?",":"",io[i]);puts("]}");
}
#endif
