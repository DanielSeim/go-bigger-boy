-- SPDX-License-Identifier: GPL-3.0-or-later
local output = assert(io.open(os.getenv("GBB_HANDOFF_REPORT"), "w"))
local variant = os.getenv("GBB_HANDOFF_CASE")
local field = 0
local previous = -1
local markers = 0

emu.addMemoryCallback(function(_, value)
    if value ~= 0xA1 and value ~= 0xB1 then return end
    markers = markers + 1
    assert(markers <= 8, "too many authored port markers")
    output:write(string.format("port %d %02X\n", field, value))
end, emu.callbackType.write, 0xF7, 0xF7, emu.cpuType.spc, emu.memType.spcMemory)

local function matches(address, value)
    -- Retain equality to our cartridge's markers only.
    return emu.read(address, emu.memType.spcRam) == value and 1 or 0
end

emu.addEventCallback(function(cpu)
    if cpu ~= emu.cpuType.snes then return end
    field = field + 1
    local flags
    if variant == "two-uploads" then
        flags = matches(0x600, 0x3C) | (matches(0x700, 0xC3) << 1)
              | (matches(0x600, 0x5D) << 2) | (matches(0x700, 0xD5) << 3)
    else
        flags = matches(0x2A00, 0x8F) | (matches(0x2A01, 0xA1) << 1)
              | (matches(0x2A02, 0xF7) << 2)
    end
    if flags ~= previous then
        output:write(string.format("matches %d %02X\n", field, flags))
        previous = flags
    end
    if field == 600 then
        output:write(string.format("complete %d %02X\n", field, markers))
        output:close()
        emu.stop(0)
    end
end, emu.eventType.endFrame)
