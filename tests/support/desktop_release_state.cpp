// SPDX-License-Identifier: GPL-3.0-or-later
// Inspect an owned smoke snapshot through the public core API.
#include "gameboy/emulator.hpp"
#include <fstream>
#include <iterator>
#include <iostream>
std::vector<std::uint8_t> bytes(const char*p){std::ifstream f(p,std::ios::binary);if(!f)throw std::runtime_error("missing input");return {std::istreambuf_iterator<char>{f},{}};}
int main(int argc,char**argv){try{if(argc!=3)return 2;auto rom=bytes(argv[1]);gameboy::Emulator e{gameboy::Cartridge{rom}};auto s=bytes(argv[2]);e.load_state(s);e.bus().write8(0,10);std::cout<<"{\"version\":"<<unsigned(s[8])<<",\"pc\":"<<e.cpu().registers().pc<<",\"cycles\":"<<e.cpu().total_cycles()<<",\"startup\":"<<unsigned(e.bus().read8(0xa000))<<",\"input\":"<<unsigned(e.bus().read8(0xa001))<<",\"frames\":"<<unsigned(e.bus().read8(0xa002))<<"}\n";}catch(const std::exception&x){std::cerr<<x.what()<<'\n';return 1;}}
