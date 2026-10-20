// SPDX-License-Identifier: GPL-3.0-or-later
// ROM TARGETS_8MHZ PREFIX [--plain]. Owned boot, CGB-E, bytes-only loading.
// --plain omits extra memory/state artifacts; capture and hashing are identical.
#include "gameboy/emulator.hpp"
#include "graphics_capture.h"
#include <fstream>
#include <iterator>
#include <stdexcept>
#include <string_view>
#include <vector>
int main(int argc,char** argv) {
    if(argc!=4&&(argc!=5||std::string_view(argv[4])!="--plain"))return 2;
    uint64_t targets[8];const unsigned count=graphics_targets(argv[2],targets);if(!count)return 2;
    try{
        std::ifstream input(argv[1],std::ios::binary);if(!input)return 2;
        std::vector<std::uint8_t> rom{std::istreambuf_iterator<char>{input},{}};
        if(rom.size()<0x150||!(rom[0x143]&128)||!graphics_rom_type(rom[0x147]))return 2;
        gameboy::Emulator e{gameboy::Cartridge{rom},gameboy::HardwareModel::cgb_e,gameboy::BootRomMode::replacement};
        if(e.bus().cartridge().has_rtc())return 2; // Host-clock RTC needs a separate experiment.
        e.set_dmg_compatibility_colors(false);unsigned frames=0,zeros=0;
        auto step=[&]{
            const auto before=e.bus().debug_normalized_clocks();(void)e.step();
            if(e.bus().debug_normalized_clocks()==before){if(++zeros>1024)throw std::runtime_error("stalled clock");}else zeros=0;
            if(e.frame_ready()){++frames;e.consume_frame();(void)e.take_audio_samples();}
        };
        while(e.bus().boot_rom_enabled()){
            step();if(e.bus().debug_normalized_clocks()>GRAPHICS_CLOCK_LIMIT)return 3;
        }
        if(e.cpu().registers().pc!=0x100)return 3;
        const auto origin=e.bus().debug_normalized_clocks();frames=0;
        for(unsigned t=0;t<count;++t){
            while(e.bus().debug_normalized_clocks()-origin<targets[t])step();
            const auto state=e.save_state();
            uint8_t io[16];for(unsigned i=0;i<16;++i)io[i]=e.bus().read8(0xff00|graphics_registers[i]);
            if(argc==4){
                uint8_t memory[GRAPHICS_MEMORY_SIZE];unsigned n=0;
                for(unsigned bank=0;bank<2;++bank)for(unsigned off=0;off<8192;++off)memory[n++]=e.bus().debug_read_vram(bank,off);
                for(unsigned off=0;off<160;++off)memory[n++]=e.bus().debug_read_oam(off);
                for(unsigned off=0;off<64;++off)memory[n++]=e.bus().debug_read_cgb_bg_palette(off);
                for(unsigned off=0;off<64;++off)memory[n++]=e.bus().debug_read_cgb_object_palette(off);
                if(!graphics_binary(argv[3],targets[t],"mem",memory,n)||
                   !graphics_binary(argv[3],targets[t],"state",state.data(),state.size()))return 3;
                if(e.save_state()!=state)return 3;
            }
            if(!graphics_ppm(argv[3],targets[t],e.framebuffer().data()))return 3;
            const auto r=e.cpu().registers();
            graphics_print("gbb",targets[t],e.bus().debug_normalized_clocks()-origin,e.cpu().total_cycles(),frames,
                r.pc,r.sp,(r.a<<8)|r.f,(r.b<<8)|r.c,(r.d<<8)|r.e,(r.h<<8)|r.l,
                e.bus().debug_ppu_scanline(),e.bus().debug_ppu_dot(),io,state.size(),graphics_hash(state.data(),state.size()));
        }return 0;
    }catch(const std::exception& e){std::fprintf(stderr,"graphics capture failed: %s\n",e.what());return 3;}
}
