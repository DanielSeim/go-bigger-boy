/* SPDX-License-Identifier: GPL-3.0-or-later
 * Public-API authored CPU-read probe for pinned SameBoy 1.0.3. No core code.
 * ROM OWNED_BOOT SAMPLE_COUNT. Terminal PC=7000, 100M normalized-clock bound.
 */
#include "Core/gb.h"
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
static uint32_t rgb(GB_gameboy_t*g,uint8_t r,uint8_t b,uint8_t c) {
    (void)g; return (uint32_t)r<<16|(uint32_t)b<<8|c;
}
static void log_message(GB_gameboy_t*g,const char*t,GB_log_attributes_t a) {
    (void)g;(void)a;fputs(t,stderr);
}
int main(int argc,char**argv) {
    if(argc!=4||argv[3][0]<'0'||argv[3][0]>'9')return 2;
    char*end;errno=0;unsigned long count=strtoul(argv[3],&end,10);
    if(errno||*end||!count||count>512)return 2;
    GB_random_seed(0);GB_gameboy_t*g=GB_alloc();if(!g)return 3;
    if(!GB_init(g,GB_MODEL_CGB_E)){GB_dealloc(g);return 3;}
    int result=3;uint32_t pixels[160*144]={0};
    GB_set_log_callback(g,log_message);GB_debugger_set_disabled(g,true);
    GB_set_border_mode(g,GB_BORDER_NEVER);GB_set_color_correction_mode(g,GB_COLOR_CORRECTION_DISABLED);
    GB_set_pixels_output(g,pixels);GB_set_rgb_encode_callback(g,rgb);
    GB_set_turbo_mode(g,true,true);GB_set_turbo_cap(g,0);
    if(GB_load_rom(g,argv[1])||GB_load_boot_rom(g,argv[2]))goto done;
    size_t size;uint16_t bank;
    const uint8_t*rom=GB_get_direct_access(g,GB_DIRECT_ACCESS_ROM,&size,&bank);
    if(!rom||size!=32768||rom[0x147])goto done;
    uint64_t clocks=0;unsigned zeros=0;
    while(clocks<100000000){
        if((GB_read_memory(g,0xff50)&1)&&GB_get_registers(g)->pc==0x7000){
            if(!GB_is_cgb_in_cgb_mode(g))goto done;
            printf("{\"pc\":28672,\"clocks_8mhz\":%llu,\"values\":[",(unsigned long long)clocks);
            for(unsigned i=0;i<count;i++)printf("%s%u",i?",":"",GB_read_memory(g,(uint16_t)(0xc000+i)));
            puts("]}");result=0;break;
        }
        unsigned step=GB_run(g);clocks+=step;
        if(!step&&++zeros>1024)break;
        if(step)zeros=0;
    }
done:
    GB_free(g);GB_dealloc(g);return result;
}
