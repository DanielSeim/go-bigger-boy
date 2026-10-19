/* SPDX-License-Identifier: GPL-3.0-or-later
 * Optional experimental control, NOT a measured hardware power-on pattern.
 * Before executing any boot instruction, make SameBoy's undefined memory
 * match GBB's documented cold-memory defaults. No save/battery file is loaded.
 * Does not establish equality of hidden peripheral state or RTC epochs.
 */
#ifndef GBB_SAMEBOY_POWER_ON_MEMORY_H
#define GBB_SAMEBOY_POWER_ON_MEMORY_H
static int sameboy_gbb_power_on_memory(GB_gameboy_t *gb) {
    size_t size;
    uint16_t bank;
    uint8_t *memory = GB_get_direct_access(gb, GB_DIRECT_ACCESS_ROM, &size, &bank);
    /* GBB gives MBC7 EEPROM a different erased value; that controller needs
     * its own explicit experiment rather than this SRAM control. */
    if (!memory || size < 0x150 || memory[0x147] == 0x22) return 0;
    memory = GB_get_direct_access(gb, GB_DIRECT_ACCESS_RAM, &size, &bank);
    if (!memory || size != 32768) return 0;
    uint32_t seed = UINT32_C(0x6D2B79F5);
    for (size_t i = 0; i < size; ++i) {
        seed ^= seed << 13; seed ^= seed >> 17; seed ^= seed << 5;
        memory[i] = (uint8_t)(seed >> 24);
    }
    const GB_direct_access_t regions[] = {
        GB_DIRECT_ACCESS_HRAM, GB_DIRECT_ACCESS_VRAM, GB_DIRECT_ACCESS_OAM,
        GB_DIRECT_ACCESS_CART_RAM};
    for (unsigned i = 0; i < sizeof(regions) / sizeof(regions[0]); ++i) {
        memory = GB_get_direct_access(gb, regions[i], &size, &bank);
        if ((i == 0 && size != 127) || (i == 1 && size != 16384)
                || (i == 2 && size != 160) || (size && !memory)) return 0;
        if (memory) memset(memory, 0, size);
    }
    /* Use the public palette writes so the reference's RGB caches stay valid. */
    for (unsigned i = 0; i < 64; ++i) {
        GB_write_memory(gb, 0xff68, i); GB_write_memory(gb, 0xff69, 255);
        GB_write_memory(gb, 0xff6a, i); GB_write_memory(gb, 0xff6b, 255);
    }
    GB_write_memory(gb, 0xff68, 0); GB_write_memory(gb, 0xff6a, 0);
    return 1;
}
#endif
