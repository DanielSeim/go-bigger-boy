-- SPDX-License-Identifier: GPL-3.0-or-later
-- Run against an authored ICD stages cartridge through Mesen's test runner.
local source = assert(io.open(os.getenv("GBB_ICD_IPL"), "rb"))
local image = source:read("*a")
source:close()
assert(#image == 64)
for offset = 0, 63 do
    local value = image:byte(offset + 1)
    emu.write(offset, value, emu.memType.spcRom)
    assert(emu.read(offset, emu.memType.spcRom) == value)
end
emu.setState({["spc.pc"] = image:byte(63) | image:byte(64) << 8})

local field = 0
local done
local function capture(filename)
    local size = emu.getScreenSize()
    local output = assert(io.open(filename, "wb"))
    output:write(string.format("P6\n%d %d\n255\n", size.width, size.height))
    for _, pixel in ipairs(emu.getScreenBuffer()) do
        output:write(string.char((pixel >> 16) & 255, (pixel >> 8) & 255, pixel & 255))
    end
    output:close()
end
emu.addEventCallback(function()
    field = field + 1
    if not done and emu.read(0x1858, emu.memType.snesWorkRam) == 0xA7 then
        done = field
    end
    if field == 3300 then
        emu.stop(1)
    elseif done and field == done + 61 then
        capture("first.ppm")
    elseif done and field == done + 121 then
        capture("last.ppm")
        local output = assert(io.open("stages.bin", "wb"))
        for address = 0x1840, 0x185f do
            output:write(string.char(emu.read(address, emu.memType.snesWorkRam)))
        end
        output:close()
        emu.stop(0)
    end
end, emu.eventType.endFrame)
