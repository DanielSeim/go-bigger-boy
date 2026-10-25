/* SPDX-License-Identifier: GPL-3.0-or-later
 * Owned public-API observer for pinned SameBoy 1.0.3, ABI 15.
 * ROM PRIVATE_BOOT MODEL MARKER_PC OUTPUT.ppm. Cold boot, never overrides PC.
 * Does not serialize firmware or log its instructions.
 */
#include "Core/gb.h"
#include "Core/display.h"
#include "Core/debugger.h"
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned frames;
static void log_message(GB_gameboy_t *gb, const char *text, GB_log_attributes_t attributes) {
    (void)gb; (void)attributes;
    fputs(text, stderr);
}
static void vblank(GB_gameboy_t *gb, GB_vblank_type_t type) {
    (void)gb;
    if (type == GB_VBLANK_TYPE_NORMAL_FRAME) ++frames;
}
static uint32_t rgb(GB_gameboy_t *gb, uint8_t r, uint8_t g, uint8_t b) {
    (void)gb;
    return (uint32_t)r << 16 | (uint32_t)g << 8 | b;
}
int main(int argc, char **argv) {
    if (argc != 6) return 2;
    GB_model_t model;
    if (!strcmp(argv[3], "cgb-c")) model = GB_MODEL_CGB_C;
    else if (!strcmp(argv[3], "cgb-e")) model = GB_MODEL_CGB_E;
    else return 2;
    char *end;
    unsigned long marker = strtoul(argv[4], &end, 0);
    if (*end || marker < 0x150 || marker >= 0x3000) return 2;
    GB_random_seed(0);
    GB_gameboy_t *gb = GB_alloc();
    if (!gb || !GB_init(gb, model)) return 3;
    GB_set_log_callback(gb, log_message);
    int result = 3;
    uint32_t pixels[160 * 144] = {0};
    if (GB_load_boot_rom(gb, argv[2]) || GB_load_rom(gb, argv[1])) goto done;
    GB_debugger_set_disabled(gb, true);
    GB_set_border_mode(gb, GB_BORDER_NEVER);
    GB_set_color_correction_mode(gb, GB_COLOR_CORRECTION_DISABLED);
    GB_set_rgb_encode_callback(gb, rgb);
    GB_set_pixels_output(gb, pixels);
    GB_set_vblank_callback(gb, vblank);
    GB_set_turbo_mode(gb, true, true);
    GB_set_turbo_cap(gb, 0);
    if (GB_get_registers(gb)->pc != 0) goto done;
    int handoff = 0, entry = 0, measurement = 0, ready = 0;
#ifdef GBB_IO_STACK_OBSERVER
    enum { record_size = 14 };
    const char *only = getenv("GBB_IO_STACK_MEASUREMENT_ONLY");
    int measurement_only = only && !strcmp(only, "1");
#else
    enum { record_size = 3 };
#endif
    unsigned ready_frames = 0, raw[record_size] = {0};
    uint64_t clocks = 0, measured_at = 0;
    for (unsigned steps = 0; steps < 30000000 && clocks < 120000000; ++steps) {
        unsigned pc = GB_get_registers(gb)->pc;
        if ((GB_read_memory(gb, 0xff50) & 1) && pc == 0x100) handoff = 1;
        if (handoff && pc == 0x150) entry = 1;
        if (entry && pc == marker && !measurement) {
            measurement = 1;
            measured_at = clocks;
            for (unsigned i = 0; i < record_size; ++i) raw[i] = GB_read_memory(gb, 0xc000 + i);
#ifdef GBB_IO_STACK_OBSERVER
            if (measurement_only) break;
#endif
        }
        clocks += GB_run(gb);
        if (!ready && measurement && GB_read_memory(gb, 0xc010) == 0xd0 &&
            GB_read_memory(gb, 0xc011) == 0x4e && GB_read_memory(gb, 0xc012) == 2) {
            ready = 1;
            ready_frames = frames;
        }
        if (ready && frames >= ready_frames + 2) break;
    }
    printf("{\"core\":\"sameboy\",\"model\":\"%s\",\"boot\":\"private-full\","
        "\"initial_pc\":0,\"handoff\":%s,\"entry\":%s,\"measurement\":%s,"
        "\"presentation\":%s,\"frames\":%u,\"measurement_clock\":%" PRIu64 ","
        "\"raw\":[", argv[3], handoff ? "true" : "false",
        entry ? "true" : "false", measurement ? "true" : "false",
        ready && frames >= ready_frames + 2 ? "true" : "false",
        ready ? frames - ready_frames : 0, measured_at);
    for (unsigned i = 0; i < record_size; ++i) printf("%s%u", i ? "," : "", raw[i]);
#ifdef GBB_IO_STACK_OBSERVER
    printf("],\"measurement_only\":%s,\"raw_after\":[", measurement_only ? "true" : "false");
    for (unsigned i = 0; i < record_size; ++i)
        printf("%s%u", i ? "," : "", GB_read_memory(gb, 0xc000 + i));
    printf("],\"post_recovery\":[");
    for (unsigned i = 0; i < 3; ++i)
        printf("%s%u", i ? "," : "", GB_read_memory(gb, 0xc020 + i));
#endif
    printf("],\"rows\":[");
    for (unsigned y = 0; y < 18; ++y) {
        printf("%s\"", y ? "," : "");
        for (unsigned x = 0; x < 20; ++x) {
            unsigned v = GB_read_memory(gb, 0x9800 + y * 32 + x) + 32;
            putchar(v >= 32 && v <= 90 && v != '"' && v != '\\' ? v : '?');
        }
        putchar('"');
    }
    puts("]}");
#ifdef GBB_IO_STACK_OBSERVER
    if (measurement_only) {
        result = handoff && entry && measurement ? 0 : 3;
        goto done;
    }
#endif
    if (!handoff || !entry || !measurement || !ready || frames < ready_frames + 2) goto done;
    FILE *out = fopen(argv[5], "wb");
    if (!out) goto done;
    fputs("P6\n160 144\n255\n", out);
    for (unsigned i = 0; i < 160 * 144; ++i) {
        fputc(pixels[i] >> 16 & 255, out);
        fputc(pixels[i] >> 8 & 255, out);
        fputc(pixels[i] & 255, out);
    }
    result = ferror(out) ? 3 : 0;
    if (fclose(out)) result = 3;
done:
    GB_free(gb);
    GB_dealloc(gb);
    return result;
}
