/* SPDX-License-Identifier: GPL-3.0-or-later
 * ROM OWNED_BOOT TARGETS_8MHZ PREFIX [--plain]. Pinned SameBoy 1.0.3 ABI 15.
 * Read-only graphics/state inspection after the ordinary capture LY sync.
 * Initial memory control is applied before any emulated boot instruction.
 */
#ifndef GB_INTERNAL
#define GB_INTERNAL
#endif
#include "Core/gb.h"
#include "graphics_capture.h"
#include "sameboy_power_on_memory.h"
#include <stddef.h>
_Static_assert(STRUCT_VERSION==15,"Pinned reference headers required");
static unsigned frames;
static void log_message(GB_gameboy_t* g,const char* s,GB_log_attributes_t a){(void)g;(void)a;fputs(s,stderr);}
static void frame(GB_gameboy_t* g,GB_vblank_type_t t){(void)g;if(t==GB_VBLANK_TYPE_NORMAL_FRAME)++frames;}
static uint32_t rgb(GB_gameboy_t* g,uint8_t r,uint8_t b,uint8_t c){(void)g;return(uint32_t)r<<16|(uint32_t)b<<8|c;}
static uint8_t* state(GB_gameboy_t* g,size_t* n){
    *n=GB_get_save_state_size(g);if(!*n||*n>2097152)return NULL;
    uint8_t* s=malloc(*n);if(!s)return NULL;GB_save_state_to_buffer(g,s);
    /* Mask only the unused host RTC epoch in this diagnostic copy. Never
     * change emulated memory or an active RTC. These inputs have no RTC. */
    size_t off=GB_SECTION_SIZE(header)+7*sizeof(uint32_t)+GB_SECTION_SIZE(core_state)+
        GB_SECTION_SIZE(dma)+GB_SECTION_SIZE(mbc)+GB_SECTION_SIZE(hram)+GB_SECTION_SIZE(timing)+
        GB_SECTION_SIZE(apu)+offsetof(GB_gameboy_t,last_rtc_second)-GB_SECTION_OFFSET(rtc);
    if(off+sizeof(g->last_rtc_second)>*n){free(s);return NULL;}
    memset(s+off,0,sizeof(g->last_rtc_second));return s;
}
int main(int argc,char** argv){
    if(argc!=5&&(argc!=6||strcmp(argv[5],"--plain")))return 2;
    uint64_t targets[8];unsigned count=graphics_targets(argv[3],targets);if(!count)return 2;
    GB_random_seed(0);GB_gameboy_t* g=GB_alloc();if(!g)return 3;
    if(!GB_init(g,GB_MODEL_CGB_E)){GB_dealloc(g);return 3;}
    int result=3;uint32_t pixels[160*144]={0};
    GB_set_log_callback(g,log_message);
    GB_debugger_set_disabled(g,true);GB_set_border_mode(g,GB_BORDER_NEVER);
    GB_set_color_correction_mode(g,GB_COLOR_CORRECTION_DISABLED);
    GB_set_rgb_encode_callback(g,rgb);GB_set_pixels_output(g,pixels);GB_set_vblank_callback(g,frame);
    GB_set_turbo_mode(g,true,true);GB_set_turbo_cap(g,0);
    if(GB_load_rom(g,argv[1])||GB_load_boot_rom(g,argv[2]))goto done;
    size_t n;uint16_t bank;const uint8_t* rom=GB_get_direct_access(g,GB_DIRECT_ACCESS_ROM,&n,&bank);
    if(!rom||n<0x150||!(rom[0x143]&128)||!graphics_rom_type(rom[0x147])){result=2;goto done;}
    if(!sameboy_gbb_power_on_memory(g))goto done;
    uint64_t clocks=0;unsigned zeros=0;
    while(!(GB_read_memory(g,0xff50)&1)||GB_get_registers(g)->pc!=0x100){
        unsigned d=GB_run(g);clocks+=d;if(!d){if(++zeros>1024)goto done;}else zeros=0;
        if(clocks>GRAPHICS_CLOCK_LIMIT)goto done;
    }
    /* Preserve the existing elapsed-capture adapter's handoff sync sequence. */
    (void)GB_read_memory(g,0xff04);(void)GB_read_memory(g,0xff40);(void)GB_read_memory(g,0xff44);
    (void)GB_read_memory(g,0xff44);(void)GB_read_memory(g,0xff41);
    clocks=0;frames=0;
    for(unsigned t=0;t<count;++t){
        while(clocks<targets[t]){
            unsigned d=GB_run(g);clocks+=d;if(!d){if(++zeros>1024)goto done;}else zeros=0;
        }
        (void)GB_read_memory(g,0xff44); // Same synchronization used by existing captures.
        size_t state_n;uint8_t* saved=state(g,&state_n);if(!saved)goto done;
        const uint64_t hash=graphics_hash(saved,state_n);
        uint8_t io[16];for(unsigned i=0;i<16;++i)io[i]=g->io_registers[graphics_registers[i]];
        io[1]|=128;io[12]=0x7e|(g->cgb_double_speed?128:0)|(io[12]&1);
        io[13]=0xfe|g->cgb_vram_bank;io[14]|=64;io[15]|=64;
        if(argc==5){
            fprintf(stderr,"REFERENCE_PIPELINE target=%" PRIu64 " output_x=%u fetcher=%u tile=%u attr=%u low=%u high=%u bg_fifo=%u obj_fifo=%u window=%u sprites=%u\n",
                targets[t],g->position_in_line,g->fetcher_state,g->current_tile,g->current_tile_attributes,
                g->current_tile_data[0],g->current_tile_data[1],g->bg_fifo.size,g->oam_fifo.size,
                g->window_is_being_fetched,g->n_visible_objs);
            uint8_t memory[GRAPHICS_MEMORY_SIZE];size_t offset=0;
            const GB_direct_access_t regions[]={GB_DIRECT_ACCESS_VRAM,GB_DIRECT_ACCESS_OAM,GB_DIRECT_ACCESS_BGP,GB_DIRECT_ACCESS_OBP};
            const size_t sizes[]={16384,160,64,64};int ok=1;
            for(unsigned i=0;i<4;++i){
                const uint8_t* data=GB_get_direct_access(g,regions[i],&n,&bank);
                if(!data||n!=sizes[i]){ok=0;break;}memcpy(memory+offset,data,n);offset+=n;
            }
            if(!ok||!graphics_binary(argv[4],targets[t],"mem",memory,offset)||
               !graphics_binary(argv[4],targets[t],"state",saved,state_n)){free(saved);goto done;}
            size_t check_n;uint8_t* check=state(g,&check_n);
            ok=check&&check_n==state_n&&!memcmp(saved,check,state_n);free(check);
            if(!ok){free(saved);goto done;}
        }
        if(!graphics_ppm(argv[4],targets[t],pixels)){free(saved);goto done;}
        const GB_registers_t* r=GB_get_registers(g);
        graphics_print("sameboy",targets[t],clocks,0,frames,r->pc,r->sp,r->af,r->bc,r->de,r->hl,
            g->current_line,g->cycles_for_line,io,state_n,hash);
        free(saved);
    }result=0;
 done:GB_free(g);GB_dealloc(g);return result;
}
