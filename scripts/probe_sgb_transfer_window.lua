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
local captureBus = os.getenv("GBB_TRANSFER_BUS") == "1"
local capturePolls = os.getenv("GBB_TRANSFER_POLLS") == "1"
local capturePhase = os.getenv("GBB_TRANSFER_PHASE") == "1"
local phaseEvents = 0
local firstPollField = nil
local pollEvents = 0
local maxPollEvents = 8192
local lastStatus = {}
local registerEvents = 0
local pollFields = tonumber(os.getenv("GBB_TRANSFER_POLL_FIELDS")) or 0
local replay = os.getenv("GBB_TRANSFER_REPLAY") == "1"
local snapshot, savedField, savedPhase, savedPackets
local restoring = false
local function clock()
    return assert(emu.getState()["memoryManager.masterClock"])
end
local function observePhase(kind, value)
    if finished ~= nil or restoring then return end
    phaseEvents = phaseEvents + 1
    assert(phaseEvents <= 128, "startup phase observation exceeded its bound")
    local state = emu.getState()
    output:write(string.format("%s,%d,%d,%d,%d\n", kind, field,
        assert(state["memoryManager.masterClock"]), assert(state["ppu.scanline"]), value))
end
local function onNextInstruction(action)
    local event, cpu, memory = emu.callbackType.exec, emu.cpuType.snes, emu.memType.snesMemory
    local reference
    reference = emu.addMemoryCallback(function()
        emu.removeMemoryCallback(reference, event, 0, 0xFFFFFF, cpu, memory)
        action()
    end, event, 0, 0xFFFFFF, cpu, memory)
end
local function registerAccess(operation, address, value)
    if phase == nil or finished ~= nil or restoring then return end
    local port = address & 0xFFFF
    if port == 0x6002 and capturePolls and field < firstPollField + pollFields and pollEvents < maxPollEvents then
        -- Keep a separate bounded sample before suppressing repeated values.
        local state = emu.getState()
        pollEvents = pollEvents + 1
        output:write(string.format("register_poll,%d,%d,%d,%d,%d,%d\n", field, phase,
            assert(state["memoryManager.masterClock"]), address, value, assert(state["ppu.scanline"])))
    end
    if port == 0x6000 or port == 0x6002 then
        if lastStatus[port] == value then return end
        lastStatus[port] = value
    end
    registerEvents = registerEvents + 1
    assert(registerEvents <= 2048, "ICD register observation exceeded its bound")
    output:write(string.format("register_%s,%d,%d,%d,%d,%d\n",
        operation, field, phase, clock(), address, value))
end
local function registerRead(address, value) registerAccess("read", address, value) end
local function registerWrite(address, value) registerAccess("write", address, value) end
for bank = 0, 0xBF do
    if bank < 0x40 or bank >= 0x80 then
        local port = (bank << 16) | 0x7000
        emu.addMemoryCallback(function(_, value)
            if phase == nil or finished ~= nil or (value ~= 0x81 and value ~= 0x79) then return end
            packets = packets + 1
            assert(packets <= 8)
            output:write(string.format("%spacket,%d,%d,%d,%d\n",
                restoring and "restored_" or "", field, phase, clock(), value))
        end, emu.callbackType.read, port, port, emu.cpuType.snes, emu.memType.snesMemory)
        if captureBus then
            local base = bank << 16
            local read = emu.callbackType.read
            local write = emu.callbackType.write
            local cpu, memory = emu.cpuType.snes, emu.memType.snesMemory
            emu.addMemoryCallback(registerRead, read, port, port + 15, cpu, memory)
            emu.addMemoryCallback(registerRead, read, base | 0x6000, base | 0x6002, cpu, memory)
            emu.addMemoryCallback(registerWrite, write, base | 0x6001, base | 0x6001, cpu, memory)
        end
        if capturePhase then
            local port = (bank << 16) | 0x6003
            emu.addMemoryCallback(function(_, value)
                observePhase("guest_control", value)
            end, emu.callbackType.write, port, port,
                emu.cpuType.snes, emu.memType.snesMemory)
        end
    end
end
if capturePhase then
    emu.addMemoryCallback(function(_, value)
        observePhase("guest_lcd", value)
    end, emu.callbackType.write, 0xFF40, 0xFF40, emu.cpuType.gameboy, emu.memType.gameboyMemory)
end
local function observe_write(address, value)
    if phase == nil then return end
    output:write(string.format("%swrite,%d,%d,%d,%d,%d\n",
        restoring and "restored_" or "", field, phase, clock(), address, value))
end
for _, address in ipairs({0x7F2000, 0x7F2FFF, 0x7F3000}) do
    emu.addMemoryCallback(observe_write, emu.callbackType.write, address, address,
        emu.cpuType.snes, emu.memType.snesMemory)
end
emu.addMemoryCallback(function(_, value)
    if value == 0x57 or phase ~= nil then
        phase = value
        if not restoring then
            output:write(string.format("marker,%d,%d,%d\n", field, value, clock()))
        end
    end
    if value == 0x57 then
        joyp_writes = 0
        firstPollField = field
    end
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
    if replay and snapshot == nil and joyp_writes == nil and packets == 1 and finished == nil then
        onNextInstruction(function()
            savedField, savedPhase, savedPackets = field, phase, packets
            snapshot = assert(emu.createSavestate())
            output:write(string.format("saved,%d,%d\n", savedField, clock()))
        end)
        return
    end
    if finished == nil or field < finished + 20 then return end
    local wram = emu.memType.snesWorkRam
    if not restoring then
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
    end
    output:write(string.format("%sedges,%d,%d,%d\n", restoring and "restored_" or "", emu.read(0x12000, wram),
        emu.read(0x12FFF, wram), emu.read(0x13000, wram)))
    if replay and not restoring then
        assert(snapshot, "could not snapshot a transfer in flight")
        onNextInstruction(function()
            restoring = true
            finished = nil
            field, phase, packets = savedField, savedPhase, savedPackets
            emu.loadSavestate(snapshot)
        end)
        return
    end
    output:write(string.format("complete,%d\n", field))
    output:close()
    emu.stop(0)
end, emu.eventType.endFrame)
