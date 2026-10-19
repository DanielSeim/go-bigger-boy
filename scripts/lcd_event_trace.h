/* SPDX-License-Identifier: GPL-3.0-or-later
 * Bounded, host-only event sink shared by optional elapsed-clock adapters.
 * Poll transitions are bracketed by instruction/idle boundaries, NOT exact
 * hardware-edge timestamps. Never align traces by fitted frame/clock shifts.
 */
#ifndef GBB_LCD_EVENT_TRACE_H
#define GBB_LCD_EVENT_TRACE_H
#include <stdint.h>
#include <stdio.h>
#define LCD_EVENT_LIMIT 262144u

typedef struct {
    FILE *file;
    unsigned count, failed, ly, mode, frames;
} LcdEventTrace;
static int lcd_event_open(LcdEventTrace *t, const char *path) {
    if (!path) return 1;
    t->file = fopen(path, "wbx");
    return t->file != NULL;
}
static int lcd_event_reserve(LcdEventTrace *t) {
    if (!t->file || t->failed) return 0;
    if (t->count == LCD_EVENT_LIMIT) { t->failed = 1; return 0; }
    ++t->count;
    return 1;
}
static void lcd_event_write(LcdEventTrace *t, uint64_t begin, uint64_t end,
                            unsigned pc, unsigned old, unsigned value,
                            const char *phase) {
    if (lcd_event_reserve(t) && fprintf(t->file,
        "{\"event\":\"lcdc_write\",\"begin_8mhz\":%llu,\"end_8mhz\":%llu,"
        "\"pc\":%u,\"old\":%u,\"value\":%u,\"phase\":\"%s\"}\n",
        (unsigned long long)begin, (unsigned long long)end, pc, old, value, phase) < 0)
        t->failed = 1;
}
static void lcd_event_poll(LcdEventTrace *t, uint64_t begin, uint64_t end,
                           unsigned pc, unsigned ly, unsigned mode, unsigned frames) {
    if (ly != t->ly || (mode == 1) != (t->mode == 1)) {
        if (lcd_event_reserve(t) && fprintf(t->file,
            "{\"event\":\"ppu_transition\",\"begin_8mhz\":%llu,\"end_8mhz\":%llu,"
            "\"pc\":%u,\"old_ly\":%u,\"ly\":%u,\"old_mode\":%u,\"mode\":%u}\n",
            (unsigned long long)begin, (unsigned long long)end,
            pc, t->ly, ly, t->mode, mode) < 0) t->failed = 1;
    }
    if (frames != t->frames && lcd_event_reserve(t) && fprintf(t->file,
        "{\"event\":\"frame_notification\",\"begin_8mhz\":%llu,\"end_8mhz\":%llu,"
        "\"pc\":%u,\"ly\":%u,\"previous_count\":%u,\"count\":%u}\n",
        (unsigned long long)begin, (unsigned long long)end,
        pc, ly, t->frames, frames) < 0) t->failed = 1;
    t->ly = ly; t->mode = mode; t->frames = frames;
}
static int lcd_event_close(LcdEventTrace *t) {
    if (t->file) { if (fclose(t->file)) t->failed = 1; t->file = NULL; }
    return !t->failed;
}
#endif
