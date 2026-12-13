-- SPDX-License-Identifier: GPL-3.0-or-later
local frame = 0
local allRows = os.getenv("GBB_MESEN_WITNESS") == "all-rows"
local checkpoints = {[25] = "startup", [140] = "cold", [200] = "pressed", [260] = "released"}
local finalFrame = allRows and 459 or 260
local outputDirectory = assert(os.getenv("GBB_MESEN_CAPTURE"))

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
    if allRows then
        if frame >= 280 then
            saveFrame(string.format("frame-%03d", frame))
        end
    elseif checkpoints[frame] then
        saveFrame(checkpoints[frame])
    end
    if frame == finalFrame then
        emu.stop(0)
    end
end, emu.eventType.endFrame)
