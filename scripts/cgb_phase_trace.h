/* SPDX-License-Identifier: GPL-3.0-or-later
 * Bounded observations only. Per-core dot/callback coordinates are not equal
 * physical hardware timestamps. CPU-read values are the comparison witnesses.
 */
#ifndef GBB_CGB_PHASE_TRACE_H
#define GBB_CGB_PHASE_TRACE_H
#include <stdint.h>
#include <stdio.h>
#include <inttypes.h>
#define CGB_PHASE_MAX_EVENTS 2048
#define CGB_PHASE_CLOCK_LIMIT UINT64_C(150000000)
typedef struct {
    const char *event;
    uint64_t clock, cpu_cycles;
    unsigned pc, hl, ly, physical_ly, dot, stat, flags, ie, key1, div_counter, tima;
    unsigned switches, lcd_epochs, address, value;
} CgbPhaseEvent;
static inline void cgb_phase_event(CgbPhaseEvent e) {
    fprintf(stderr,"{\"event\":\"%s\",\"clock_8mhz\":%" PRIu64 ",\"cpu_t\":%" PRIu64
        ",\"pc\":%u,\"hl\":%u,\"ly\":%u,\"physical_ly\":%u,\"dot\":%u,"
        "\"stat\":%u,\"if\":%u,\"ie\":%u,\"key1\":%u,\"div_counter\":%u,\"tima\":%u,"
        "\"switch\":%u,\"lcd_epoch\":%u,\"address\":%u,\"value\":%u}\n",
        e.event,e.clock,e.cpu_cycles,e.pc,e.hl,e.ly,e.physical_ly,e.dot,e.stat,e.flags,e.ie,
        e.key1,e.div_counter,e.tima,e.switches,e.lcd_epochs,e.address,e.value);
}
static inline uint64_t cgb_phase_hash(const uint8_t *p,size_t n) {
    uint64_t h=UINT64_C(14695981039346656037);
    for(size_t i=0;i<n;++i){h^=p[i];h*=UINT64_C(1099511628211);}return h;
}
#endif
