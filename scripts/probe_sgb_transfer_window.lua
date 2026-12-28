-- SPDX-License-Identifier: GPL-3.0-or-later
local output = assert(io.open(os.getenv("GBB_TRANSFER_TRACE"), "w"))
local ipl = os.getenv("GBB_TRANSFER_IPL")
if ipl ~= "" then
    local source = assert(io.open(ipl, "rb"))
    local image = source:read("*a")
    source:close()
    assert(#image == 64)
    for offset = 0, 63 do
        local value = image:byte(offset + 1)
        emu.write(offset, value, emu.memType.spcRom)
        assert(emu.read(offset, emu.memType.spcRom) == value)
    end
    local reset = image:byte(63) | image:byte(64) << 8
    emu.setState({["spc.pc"] = reset})
    local executed = false
    emu.addMemoryCallback(function()
        if executed then return end
        executed = true
        output:write(string.format("ipl,%d\n", reset))
    end, emu.callbackType.exec, reset, reset, emu.cpuType.spc, emu.memType.spcMemory)
end

local phase = nil
local finished = nil
local field = 0
local packets = 0
local joyp_writes = nil
local stable = os.getenv("GBB_TRANSFER_STABLE") == "1"
local function clock()
    return assert(emu.getState()["memoryManager.masterClock"])
end
for bank = 0, 0xBF do
    if bank < 0x40 or bank >= 0x80 then
        local port = (bank << 16) | 0x7000
        emu.addMemoryCallback(function(_, value)
            if phase == nil or finished ~= nil or (value ~= 0x81 and value ~= 0x79) then return end
            packets = packets + 1
            assert(packets <= 8)
            output:write(string.format("packet,%d,%d,%d,%d\n", field, phase, clock(), value))
        end, emu.callbackType.read, port, port, emu.cpuType.snes, emu.memType.snesMemory)
    end
end
local function observe_write(address, value)
    if phase == nil then return end
    output:write(string.format("write,%d,%d,%d,%d,%d\n", field, phase, clock(), address, value))
end
for _, address in ipairs({0x7F2000, 0x7F2FFF, 0x7F3000}) do
    emu.addMemoryCallback(observe_write, emu.callbackType.write, address, address,
        emu.cpuType.snes, emu.memType.snesMemory)
end
emu.addMemoryCallback(function(_, value)
    if value == 0x57 or phase ~= nil then
        phase = value
        output:write(string.format("marker,%d,%d,%d\n", field, value, clock()))
    end
    if value == 0x57 then joyp_writes = 0 end
    if value == 0xA5 then
        finished = field
        if stable then
            local wram = emu.memType.snesWorkRam
            local bytes = {}
            for offset = 0, 4095 do
                bytes[#bytes + 1] = string.format("%02x", emu.read(0x12000 + offset, wram))
            end
            output:write("deadline,", table.concat(bytes), "\n")
        end
    end
end, emu.callbackType.write, 0xFF80, 0xFF80, emu.cpuType.gameboy, emu.memType.gameboyMemory)
emu.addMemoryCallback(function(_, value)
    if joyp_writes == nil then return end
    joyp_writes = joyp_writes + 1
    -- One reset pulse, 128 data pulses, and one stop pulse. Each is
    -- followed by a release. Stop observing before any follow-up packet.
    if joyp_writes == 259 then
        assert(value == 0x20)
    elseif joyp_writes == 260 then
        assert(value == 0x30)
        output:write(string.format("request_end,%d,%d\n", field, clock()))
        joyp_writes = nil
    end
end, emu.callbackType.write, 0xFF00, 0xFF00, emu.cpuType.gameboy, emu.memType.gameboyMemory)
emu.addEventCallback(function(cpu)
    if cpu ~= emu.cpuType.snes then return end
    field = field + 1
    assert(field <= 1000, "guest did not complete")
    if finished == nil or field < finished + 20 then return end
    local wram = emu.memType.snesWorkRam
    for row = 0, 12 do
        local counts = {}
        for offset = row * 320, math.min(4095, (row + 1) * 320 - 1) do
            local value = emu.read(0x12000 + offset, wram)
            counts[value] = (counts[value] or 0) + 1
        end
        for value = 0, 255 do
            if counts[value] ~= nil then
                output:write(string.format("row,%d,%d,%d\n", row, value, counts[value]))
            end
        end
    end
    output:write(string.format("edges,%d,%d,%d\n", emu.read(0x12000, wram),
        emu.read(0x12FFF, wram), emu.read(0x13000, wram)))
    output:write(string.format("complete,%d\n", field))
    output:close()
    emu.stop(0)
end, emu.eventType.endFrame)
