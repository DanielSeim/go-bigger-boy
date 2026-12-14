-- SPDX-License-Identifier: GPL-3.0-or-later
local frame = 0
local allRows = os.getenv("GBB_MESEN_WITNESS") == "all-rows"
local checkpoints = {[25] = "startup", [140] = "cold", [200] = "pressed", [260] = "released"}
local finalFrame = allRows and 459 or 260
local outputDirectory = assert(os.getenv("GBB_MESEN_CAPTURE"))
local iplPath = os.getenv("GBB_MESEN_OPEN_IPL")
local timingStart

if iplPath then
    local file = assert(io.open(iplPath, "rb"))
    local image = file:read("*a")
    file:close()
    assert(#image == 64)
    local reset = image:byte(63) | (image:byte(64) << 8)
    for offset = 0, 63 do
        emu.write(offset, image:byte(offset + 1), emu.memType.spcRom)
        assert(emu.read(offset, emu.memType.spcRom) == image:byte(offset + 1))
    end
    -- Mesen starts its built-in IPL at FFC5. A replacement must start
    -- at its own vector, including any code preceding that address.
    emu.setState({["spc.pc"] = reset})
    assert(emu.getState()["spc.pc"] == reset)
    local instructions = {}
    emu.addMemoryCallback(function(address, value)
        if #instructions == 3 then return end
        instructions[#instructions + 1] = string.format("%04X %02X", address, value)
        if #instructions == 3 then
            local proof = assert(io.open(outputDirectory .. "/ipl-execution.txt", "w"))
            proof:write(table.concat(instructions, "\n"), "\n")
            proof:close()
        end
    end, emu.callbackType.exec, 0xFFC0, 0xFFFF, emu.cpuType.spc, emu.memType.spcMemory)
end

local function saveFrame(label)
    local size = emu.getScreenSize()
    local pixels = emu.getScreenBuffer()
    local output = assert(io.open(outputDirectory .. "/" .. label .. ".ppm", "wb"))
    output:write(string.format("P6\n%d %d\n255\n", size.width, size.height))
    local row = {}
    for i, pixel in ipairs(pixels) do
        local x = (i - 1) % size.width + 1
        row[x] = string.char((pixel >> 16) & 255, (pixel >> 8) & 255, pixel & 255)
        if x == size.width then
            output:write(table.concat(row))
        end
    end
    output:close()
end

if not allRows then
    emu.addEventCallback(function()
        emu.setInput({a = frame >= 140 and frame < 200}, 0)
    end, emu.eventType.inputPolled)
end
emu.addEventCallback(function(cpu)
    if cpu ~= emu.cpuType.snes then
        return
    end
    frame = frame + 1
    if frame == finalFrame - 8 then
        timingStart = assert(emu.getState()["memoryManager.masterClock"])
    end
    if allRows then
        if frame >= 280 then
            saveFrame(string.format("frame-%03d", frame))
        end
    elseif checkpoints[frame] then
        saveFrame(checkpoints[frame])
    end
    if frame == finalFrame then
        local clock = assert(emu.getState()["memoryManager.masterClock"])
        local timing = assert(io.open(outputDirectory .. "/frame-clocks.txt", "w"))
        timing:write(string.format("%d\n", clock - timingStart))
        timing:close()
        emu.stop(0)
    end
end, emu.eventType.endFrame)
