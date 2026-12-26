-- SPDX-License-Identifier: GPL-3.0-or-later
local output = assert(io.open(os.getenv("GBB_ORDER_TRACE"), "w"))
local ipl = os.getenv("GBB_ORDER_IPL")
local fields = assert(tonumber(os.getenv("GBB_ORDER_FIELDS")))
local sampleStart = tonumber(os.getenv("GBB_ORDER_SAMPLE_START"))
local sampleSize = tonumber(os.getenv("GBB_ORDER_SAMPLE_SIZE"))
local directoryStart = tonumber(os.getenv("GBB_ORDER_DIRECTORY_START"))
if ipl ~= "" then
    local file = assert(io.open(ipl, "rb"))
    local image = file:read("*a")
    file:close()
    assert(#image == 64)
    local reset = image:byte(63) | (image:byte(64) << 8)
    for offset = 0, 63 do
        emu.write(offset, image:byte(offset + 1), emu.memType.spcRom)
        assert(emu.read(offset, emu.memType.spcRom) == image:byte(offset + 1))
    end
    emu.setState({["spc.pc"] = reset})
    local started = false
    emu.addMemoryCallback(function()
        if started then return end
        started = true
        output:write(string.format("open-ipl-reset,0,%d,0\n", reset))
    end, emu.callbackType.exec, reset, reset, emu.cpuType.spc, emu.memType.spcMemory)
end
local field = 0
local dsp = 0
local writes = 0
output:write("kind,field,address,value\n")
emu.addMemoryCallback(function(address, value)
    if address == 0xF2 then
        dsp = value
    elseif (dsp >= 0x22 and dsp <= 0x27) or (dsp >= 0x42 and dsp <= 0x47)
            or (dsp == 0x4C and value & 0x14 ~= 0) then
        writes = writes + 1
        assert(writes <= 16384, "asset-order probe exceeded its DSP observation bound")
        output:write(string.format("D,%d,%d,%d\n", field, dsp, value))
    end
end, emu.callbackType.write, 0xF2, 0xF3, emu.cpuType.spc, emu.memType.spcMemory)
emu.addMemoryCallback(function(_, value)
    if value == 0x57 then
        output:write(string.format("play,%d,0,0\n", field))
    end
end, emu.callbackType.write, 0xFF80, 0xFF80, emu.cpuType.gameboy, emu.memType.gameboyMemory)
emu.addEventCallback(function(cpu)
    if cpu ~= emu.cpuType.snes then return end
    field = field + 1
    if field == fields then
        if directoryStart ~= nil then
            for address = directoryStart, directoryStart + 3 do
                local value = emu.read(address, emu.memType.spcDebug)
                output:write(string.format("S,%d,%d,%d\n", field, address, value))
            end
        end
        if sampleStart ~= nil then
            for address = sampleStart, sampleStart + sampleSize - 1 do
                local value = emu.read(address, emu.memType.spcDebug)
                output:write(string.format("S,%d,%d,%d\n", field, address, value))
            end
        end
        output:write(string.format("complete,%d,0,0\n", field))
        output:close()
        emu.stop(0)
    end
end, emu.eventType.endFrame)
