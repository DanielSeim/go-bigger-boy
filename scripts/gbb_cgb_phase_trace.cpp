// SPDX-License-Identifier: GPL-3.0-or-later
// Optional bounded hardware-test observer.
// ROM OWNED_BOOT cgb-c|cgb-e [--plain] [--stat-window].
// Default CPU reads are scoped to WRAM result destinations; --stat-window
// additionally brackets IF changes and records IF/STAT/LYC operations after
// the first PC=1000. These intervals are CPU steps, not electrical edges.
#include "gameboy/emulator.hpp"
#include "cgb_phase_trace.h"
#include <algorithm>
#include <fstream>
#include <iterator>
#include <string_view>
#include <vector>
struct Context {
    gameboy::Emulator* e{};
    bool plain{}, overflow{}, stat_window{}, stat_active{};
    unsigned opcode{256}, pc{}, events{}, switches{}, epochs{};
    CgbPhaseEvent before{};
};
static CgbPhaseEvent snapshot(Context& c,const char* event) {
    const auto& b=c.e->bus();const auto r=c.e->cpu().registers();
    return {event,b.debug_normalized_clocks(),c.e->cpu().total_cycles(),r.pc,
        static_cast<unsigned>((r.h<<8)|r.l),b.read8(0xff44),b.debug_ppu_scanline(),
        b.debug_ppu_dot(),b.read8(0xff41),b.read8(0xff0f),b.read8(0xffff),b.read8(0xff4d),
        b.debug_divider_counter(),b.read8(0xff05),c.switches,c.epochs,0,0};
}
static void emit(Context& c,CgbPhaseEvent event) {
    if(c.plain)return;
    if(c.events++==CGB_PHASE_MAX_EVENTS){c.overflow=true;return;}
    if(!c.overflow)cgb_phase_event(event);
}
static void instruction(void* opaque,std::uint16_t pc,std::uint8_t op) noexcept {
    auto& c=*static_cast<Context*>(opaque);c.opcode=op;c.pc=pc;
    if(op==0x10){++c.switches;auto s=c.before;s.event="stop_entry";s.pc=pc;s.switches=c.switches;emit(c,s);}
}
static void write(void* opaque,const gameboy::MemoryBus& b,std::uint16_t a,std::uint8_t v,bool before) noexcept {
    auto& c=*static_cast<Context*>(opaque);
    if(before&&a==0xff40&&(v&128)&&!(b.read8(a)&128)){
        ++c.epochs;emit(c,snapshot(c,"lcd_on_accept"));
    }
}
int main(int argc,char** argv) {
    if(argc<4||argc>6)return 2;
    bool plain=false,stat_window=false;
    for(int i=4;i<argc;++i){
        if(std::string_view(argv[i])=="--plain"&&!plain)plain=true;
        else if(std::string_view(argv[i])=="--stat-window"&&!stat_window)stat_window=true;
        else return 2;
    }
    const std::string_view model=argv[3];if(model!="cgb-c"&&model!="cgb-e")return 2;
    try {
        std::ifstream f(argv[1],std::ios::binary),bf(argv[2],std::ios::binary);
        if(!f||!bf)return 2;
        std::vector<std::uint8_t> bytes{std::istreambuf_iterator<char>{f},{}};
        std::vector<std::uint8_t> boot{std::istreambuf_iterator<char>{bf},{}};
        if(bytes.size()!=32768||!(bytes[0x143]&128)||bytes[0x147]||boot.size()!=256||
           !std::equal(boot.begin(),boot.end(),gameboy::cgb_boot_rom().begin()))return 2;
        gameboy::Emulator e{gameboy::Cartridge{bytes},model=="cgb-c"?gameboy::HardwareModel::cgb_c:gameboy::HardwareModel::cgb_e,gameboy::BootRomMode::replacement};
        Context c{};c.e=&e;c.plain=plain;c.stat_window=stat_window;
        e.debug_set_cpu_instruction_observer(instruction,&c);
        if(!c.plain)e.bus().debug_set_control_write_observer(write,&c);
        bool resume=false,complete=false;unsigned zeros=0;
        while(e.bus().debug_normalized_clocks()<CGB_PHASE_CLOCK_LIMIT&&!c.overflow){
            const auto before=e.cpu().registers();const auto begin=e.bus().debug_normalized_clocks();
            const auto remaining=e.cpu().debug_speed_switch_cycles_remaining();
            if(!c.plain)c.before=snapshot(c,"step_begin");
            if(c.stat_window&&!c.stat_active&&before.pc==0x1000){c.stat_active=true;auto s=c.before;s.event="stat_window_start";emit(c,s);}
            c.opcode=256;(void)e.step();
            if(!c.plain){
            if(c.opcode==0x10){emit(c,snapshot(c,"stop_step_end"));resume=true;}
            else if(resume&&c.opcode!=256){auto s=c.before;s.event="resume_step_begin";emit(c,s);emit(c,snapshot(c,"resume_instruction_end"));resume=false;}
            if(remaining&& !e.cpu().debug_speed_switch_cycles_remaining())emit(c,snapshot(c,"settling_end"));
            unsigned address=0;
            if(c.opcode==0x1a)address=(before.d<<8)|before.e;
            else if(c.opcode==0xf0&&c.pc+1<bytes.size())address=0xff00|bytes[c.pc+1];
            const unsigned destination=(before.h<<8)|before.l;
            if(((address==0xff44||address==0xff41||address==0xff0f)&&destination>=0xc000&&destination<0xd000)||
               (address==0xff0f&&c.stat_active)){
                auto s=snapshot(c,"cpu_read");s.pc=c.pc;s.address=address;s.value=e.cpu().registers().a;emit(c,s);
            }
            if(c.stat_active){
                if(c.before.flags!=e.bus().read8(0xff0f)){
                    auto s=c.before;s.event="if_step_begin";emit(c,s);emit(c,snapshot(c,"if_step_end"));
                }
                if(before.pc==0x48){auto s=c.before;s.event="vector_step_begin";emit(c,s);}
                if(c.opcode==0xe0&&c.pc+1<bytes.size()){
                    const unsigned a=0xff00|bytes[c.pc+1];
                    if(a==0xff41||a==0xff45||a==0xff0f){auto s=snapshot(c,"cpu_write");s.pc=c.pc;s.address=a;s.value=before.a;emit(c,s);}
                }
            }
            }
            if(c.opcode==0x40||(!e.bus().boot_rom_enabled()&&e.cpu().registers().pc==0x7000)){complete=true;break;}
            if(begin==e.bus().debug_normalized_clocks()&&++zeros>1024)break;
            if(begin!=e.bus().debug_normalized_clocks())zeros=0;
            if(e.frame_ready()){e.consume_frame();(void)e.take_audio_samples();}
        }
        if(!complete||c.overflow)return 3;
        auto state=e.save_state();const auto r=e.cpu().registers();
        std::printf("{\"schema\":\"gbb-cgb-phase-v1\",\"core\":\"gbb\",\"ppu_coordinates\":\"instruction_end\",\"model\":\"%s\",\"clock_8mhz\":%llu,\"state_hash\":%llu,\"registers\":[%u,%u,%u,%u,%u,%u],\"values\":[",argv[3],(unsigned long long)e.bus().debug_normalized_clocks(),(unsigned long long)cgb_phase_hash(state.data(),state.size()),r.b,r.c,r.d,r.e,r.h,r.l);
        for(unsigned i=0;i<1024;++i)std::printf("%s%u",i?",":"",e.bus().read8(static_cast<std::uint16_t>(0xc000+i)));
        std::puts("]}");return 0;
    }catch(...){return 3;}
}
