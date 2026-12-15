-- SPDX-License-Identifier: GPL-3.0-or-later
local frame = 0
local pitch = {}
local register = 0
local count = 0
local maximum = tonumber(os.getenv("GBB_SGB_MAX_KEYONS")) or 256
local lastFrame = tonumber(os.getenv("GBB_SGB_LAST_FIELD")) or 840
local output = assert(io.open(assert(os.getenv("GBB_SGB_KEYONS")), "w"))

emu.addMemoryCallback(function(address, value)
    if address == 0xF2 then
        register = value
        return
    end
    if register >= 0x80 then return end
    local component = register & 15
    if component == 2 or component == 3 then
        pitch[register] = value
    elseif register == 0x4C and value ~= 0 and frame >= 400 then
        if count == maximum then
            output:close()
            emu.stop(1)
            return
        end
        count = count + 1
        output:write(string.format("%d,%02X", frame, value))
        for voice = 0, 7 do
            if value & (1 << voice) ~= 0 then
                local base = voice * 16
                output:write(string.format(",%d:%04X", voice,
                    (pitch[base+2] or 0) | ((pitch[base+3] or 0) << 8)))
            end
        end
        output:write("\n")
    end
end, emu.callbackType.write, 0xF2, 0xF3, emu.cpuType.spc, emu.memType.spcMemory)

emu.addEventCallback(function(cpu)
    if cpu ~= emu.cpuType.snes then return end
    frame = frame + 1
    if frame == lastFrame then
        output:close()
        emu.stop(0)
    end
end, emu.eventType.endFrame)
