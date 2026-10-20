/* SPDX-License-Identifier: GPL-3.0-or-later
 * Optional read-only observer for pinned SameBoy 1.0.3, internal ABI 15.
 * Build with -DGB_INTERNAL.
 * ROM OWNED_BOOT cgb-c|cgb-e [--plain] [--stat-window].
 * No reference implementation code. Snapshot dot coordinates remain distinct.
 */
#ifndef GB_INTERNAL
#error Build with -DGB_INTERNAL against the pinned reference
#endif
#include "Core/gb.h"
#include "cgb_phase_trace.h"
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
_Static_assert(STRUCT_VERSION==15,"Pinned SameBoy internal ABI required");
static uint64_t clocks;
static unsigned count,switches,epochs;
static bool plain,overflow,finished,executed,in_run,stat_window,stat_active;
static uint16_t executed_pc;
static unsigned executed_op;
static CgbPhaseEvent before;
static CgbPhaseEvent snapshot(GB_gameboy_t* g,const char* event) {
    /* Raw read-only state: do not force the reference's lazy PPU to run.
     * These internal dot/LY coordinates may lag the CPU; actual executed
     * CPU-read values below are the synchronized comparison witnesses. */
    unsigned ly=g->io_registers[0x44],stat=g->io_registers[0x41]|0x80;
    const GB_registers_t* r=GB_get_registers(g);
    return (CgbPhaseEvent){event,clocks+(in_run?g->cycles_since_run:0),0,r->pc,r->hl,ly,g->current_line,
        g->cycles_for_line,stat,g->io_registers[0x0f]|0xe0,g->interrupt_enable,
        0x7e|(g->cgb_double_speed?0x80:0)|(g->io_registers[0x4d]&1),
        g->div_counter,g->io_registers[0x05],switches,epochs,0,0};
}
static void emit(CgbPhaseEvent e) {
    if(plain)return;
    if(count++==CGB_PHASE_MAX_EVENTS){overflow=true;return;}
    if(!overflow)cgb_phase_event(e);
}
static void instruction(GB_gameboy_t* g,uint16_t pc,uint8_t op) {
    (void)g;executed=true;executed_pc=pc;executed_op=op;
    if(op==0x10){++switches;CgbPhaseEvent e=before;e.event="stop_entry";e.pc=pc;e.switches=switches;emit(e);}
    if(op==0x40)finished=true;
}
static void log_message(GB_gameboy_t* g,const char* text,GB_log_attributes_t a){(void)g;(void)a;fputs(text,stderr);}
static void lcd(GB_gameboy_t* g,bool on) {
    if(on){++epochs;emit(snapshot(g,"lcd_on_accept"));}
}
static uint32_t rgb(GB_gameboy_t* g,uint8_t r,uint8_t b,uint8_t c){(void)g;return(uint32_t)r<<16|(uint32_t)b<<8|c;}
int main(int argc,char** argv) {
    if(argc<4||argc>6)return 2;
    for(int i=4;i<argc;++i){
        if(!strcmp(argv[i],"--plain")&&!plain)plain=true;
        else if(!strcmp(argv[i],"--stat-window")&&!stat_window)stat_window=true;
        else return 2;
    }
    if(strcmp(argv[3],"cgb-c")&&strcmp(argv[3],"cgb-e"))return 2;
    GB_random_seed(0);GB_gameboy_t*g=GB_alloc();if(!g)return 3;
    if(!GB_init(g,!strcmp(argv[3],"cgb-c")?GB_MODEL_CGB_C:GB_MODEL_CGB_E)){GB_dealloc(g);return 3;}
    int result=3;uint32_t pixels[160*144]={0};
    GB_set_log_callback(g,log_message);GB_debugger_set_disabled(g,true);GB_set_pixels_output(g,pixels);GB_set_rgb_encode_callback(g,rgb);
    GB_set_border_mode(g,GB_BORDER_NEVER);GB_set_turbo_mode(g,true,true);GB_set_turbo_cap(g,0);
    if(GB_load_rom(g,argv[1])||GB_load_boot_rom(g,argv[2]))goto done;
    size_t size;uint16_t bank;const uint8_t* rom=GB_get_direct_access(g,GB_DIRECT_ACCESS_ROM,&size,&bank);
    if(!rom||size!=32768||rom[0x147]||!(rom[0x143]&128))goto done;
    GB_set_execution_callback(g,instruction);if(!plain)GB_set_lcd_status_callback(g,lcd);
    unsigned zeros=0;bool resume=false;
    while(clocks<CGB_PHASE_CLOCK_LIMIT&&!overflow&&!finished){
        GB_registers_t r=*GB_get_registers(g);
        if(!plain)before=snapshot(g,"step_begin");
        if(stat_window&&!stat_active&&r.pc==0x1000){stat_active=true;CgbPhaseEvent e=before;e.event="stat_window_start";emit(e);}
        int32_t remaining=g->speed_switch_halt_countdown;
        executed=false;in_run=true;unsigned step=GB_run(g);in_run=false;clocks+=step;
        if(!step&&++zeros>1024)goto done;
        if(step)zeros=0;
        if(!plain){
        if(executed&&executed_op==0x10){emit(snapshot(g,"stop_step_end"));resume=true;}
        else if(resume&&executed){CgbPhaseEvent e=before;e.event="resume_step_begin";emit(e);emit(snapshot(g,"resume_instruction_end"));resume=false;}
        if(remaining>0&&g->speed_switch_halt_countdown<=0)emit(snapshot(g,"settling_end"));
        unsigned address=0;
        if(executed&&executed_op==0x1a)address=r.de;
        else if(executed&&executed_op==0xf0&&(size_t)executed_pc+1<size)address=0xff00|rom[executed_pc+1];
        if(((address==0xff44||address==0xff41||address==0xff0f)&&r.hl>=0xc000&&r.hl<0xd000)||
           (address==0xff0f&&stat_active)){
            CgbPhaseEvent e=snapshot(g,"cpu_read");e.pc=executed_pc;e.address=address;e.value=GB_get_registers(g)->af>>8;emit(e);
        }
        if(stat_active){
            if(before.flags!=(unsigned)(g->io_registers[0x0f]|0xe0)){CgbPhaseEvent e=before;e.event="if_step_begin";emit(e);emit(snapshot(g,"if_step_end"));}
            if(r.pc==0x48){CgbPhaseEvent e=before;e.event="vector_step_begin";emit(e);}
            if(executed&&executed_op==0xe0&&(size_t)executed_pc+1<size){
                unsigned a=0xff00|rom[executed_pc+1];
                if(a==0xff41||a==0xff45||a==0xff0f){CgbPhaseEvent e=snapshot(g,"cpu_write");e.pc=executed_pc;e.address=a;e.value=r.af>>8;emit(e);}
            }
        }
        }
        if((GB_read_memory(g,0xff50)&1)&&GB_get_registers(g)->pc==0x7000)finished=true;
    }
    if(!finished||overflow)goto done;
    const GB_registers_t*r=GB_get_registers(g);size_t n=GB_get_save_state_size(g);
    if(!n||n>2097152)goto done;
    uint8_t* state=malloc(n);if(!state)goto done;GB_save_state_to_buffer(g,state);
    size_t rtc=GB_SECTION_SIZE(header)+7*sizeof(uint32_t)+GB_SECTION_SIZE(core_state)+GB_SECTION_SIZE(dma)+GB_SECTION_SIZE(mbc)+GB_SECTION_SIZE(hram)+GB_SECTION_SIZE(timing)+GB_SECTION_SIZE(apu)+offsetof(GB_gameboy_t,last_rtc_second)-GB_SECTION_OFFSET(rtc);
    if(rtc+sizeof(g->last_rtc_second)>n){free(state);goto done;}
    memset(state+rtc,0,sizeof(g->last_rtc_second));uint64_t hash=cgb_phase_hash(state,n);free(state);
    printf("{\"schema\":\"gbb-cgb-phase-v1\",\"core\":\"sameboy\",\"ppu_coordinates\":\"raw_deferred_internal\",\"model\":\"%s\",\"clock_8mhz\":%llu,\"state_hash\":%llu,\"registers\":[%u,%u,%u,%u,%u,%u],\"values\":[",argv[3],(unsigned long long)clocks,(unsigned long long)hash,r->bc>>8,r->bc&255,r->de>>8,r->de&255,r->hl>>8,r->hl&255);
    for(unsigned i=0;i<1024;++i)printf("%s%u",i?",":"",GB_read_memory(g,(uint16_t)(0xc000+i)));
    puts("]}");result=0;
done:GB_free(g);GB_dealloc(g);return result;
}
