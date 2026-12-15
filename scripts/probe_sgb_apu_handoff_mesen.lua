-- SPDX-License-Identifier: GPL-3.0-or-later
local output = assert(io.open(os.getenv("GBB_HANDOFF_REPORT"), "w"))
local variant = os.getenv("GBB_HANDOFF_CASE")
local field = 0
local previous = -1
local markers = 0
local hook = os.getenv("GBB_HANDOFF_HOOK")
local ipl = os.getenv("GBB_HANDOFF_IPL")
local entry = assert(tonumber(os.getenv("GBB_HANDOFF_ENTRY"), 16))
local original = os.getenv("GBB_HANDOFF_ORIGINAL") == "1"
local hookReturned = false
local stopField = 600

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
    local start = false
    emu.addMemoryCallback(function()
        if start then return end
        start = true
        output:write(string.format("open-ipl-reset 0 %04X\n", reset))
    end, emu.callbackType.exec, reset, reset, emu.cpuType.spc, emu.memType.spcMemory)
end

if variant == "port-ownership" then
    local signature = {{0xF6, 0xA7}, {0xF5, 0xC4}, {0xF7, 0xA5}, {0xF4, 0x5A}}
    local nextByte = 1
    local owned = false
    local hostWrites = 0
    emu.addMemoryCallback(function(address, value)
        if owned then return end
        local expected = signature[nextByte]
        if address == expected[1] and value == expected[2] then
            nextByte = nextByte + 1
            if nextByte > #signature then
                owned = true
                output:write(string.format("owned-signature %d 5A\n", field))
            end
        else
            nextByte = (address == 0xF6 and value == 0xA7) and 2 or 1
        end
    end, emu.callbackType.write, 0xF4, 0xF7, emu.cpuType.spc, emu.memType.spcMemory)
    for bank = 0, 0x3F do
        for _, mirror in ipairs({bank, bank + 0x80}) do
            local first = (mirror << 16) | 0x2140
            emu.addMemoryCallback(function(address, value)
                if not owned then return end
                hostWrites = hostWrites + 1
                assert(hostWrites <= 64, "too many host writes after the authored signature")
                output:write(string.format("host-after-signature %d %X\n",
                                           field, ((address & 0xFFFF) << 8) | value))
            end, emu.callbackType.write, first, first + 3, emu.cpuType.snes, emu.memType.snesMemory)
        end
    end
    emu.addMemoryCallback(function(_, value)
        if value == 0x57 then
            output:write(string.format("guest-before-sound %d 57\n", field))
            stopField = math.min(stopField, field + 10)
        end
    end, emu.callbackType.write, 0xFF80, 0xFF80, emu.cpuType.gameboy, emu.memType.gameboyMemory)
    emu.addEventCallback(function(cpu)
        if cpu ~= emu.cpuType.snes then return end
        field = field + 1
        if field == stopField then
            output:write(string.format("complete %d %02X\n", field, hostWrites))
            output:close()
            emu.stop(0)
        end
    end, emu.eventType.endFrame)
    return
end

if hook ~= "" then
    emu.addMemoryCallback(function(_, value)
        if value == 0x6D or value == 0x69 then
            output:write(string.format("%s %d %02X\n",
                value == 0x6D and "hook-entry" or "hook-return", field, value))
            hookReturned = value == 0x69
        end
    end, emu.callbackType.write, 0x182F, 0x182F, emu.cpuType.snes, emu.memType.snesWorkRam)
end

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

if os.getenv("GBB_HANDOFF_PHASES") == "1" then
    local program = {0x8F, 0xA1, 0xF7, 0x2F, 0xFE}
    local delivered = false
    local host = {}
    local seen = {}
    local observeTransport = ipl ~= ""
    local function phase(name)
        if seen[name] then return end
        seen[name] = true
        output:write(string.format("%s %d %X\n", name, field,
                                   assert(emu.getState()["memoryManager.masterClock"])))
    end
    emu.addMemoryCallback(function(address, value)
        for offset, byte in ipairs(program) do
            local at = entry + offset - 1
            if (at == address and value ~= byte)
                    or (at ~= address and matches(at, byte) == 0) then
                return
            end
        end
        delivered = true
        phase("program-received")
        local pc = assert(emu.getState()["spc.pc"])
        phase(pc >= 0xFFC0 and "program-write-from-ipl-window" or "program-write-from-ram")
    end, emu.callbackType.write, entry, entry + #program - 1, emu.cpuType.spc, emu.memType.spcMemory)
    emu.addMemoryCallback(function()
        if delivered then phase("entry-executed") end
    end, emu.callbackType.exec, entry, entry, emu.cpuType.spc, emu.memType.spcMemory)
    if ipl == "" then
        emu.addMemoryCallback(function()
            phase(delivered and "ipl-final-jump" or "initial-ipl-final-jump")
            observeTransport = true
        end, emu.callbackType.exec, 0xFFFB, 0xFFFB, emu.cpuType.spc, emu.memType.spcMemory)
    end

    -- Retain phase and clock only. Raw bytes from unrelated uploads,
    -- including the original firmware's startup data, stay in the emulator.
    local function hostWrite(address, value)
        local port = address & 3
        host[port] = value
        if not observeTransport or port ~= 0
                or host[2] ~= (entry & 0xFF) or host[3] ~= (entry >> 8) then return end
        if delivered and host[1] == 0 then
            phase("host-end-write")
        elseif not delivered and host[1] == 1 then
            phase("host-start-write")
        end
    end
    for bank = 0, 0x3F do
        for _, mirror in ipairs({bank, bank + 0x80}) do
            local first = (mirror << 16) | 0x2140
            emu.addMemoryCallback(hostWrite, emu.callbackType.write, first, first + 3,
                                  emu.cpuType.snes, emu.memType.snesMemory)
        end
    end
end

emu.addEventCallback(function(cpu)
    if cpu ~= emu.cpuType.snes then return end
    field = field + 1
    local flags
    if variant == "two-uploads" then
        flags = matches(0x600, 0x3C) | (matches(0x700, 0xC3) << 1)
              | (matches(0x600, 0x5D) << 2) | (matches(0x700, 0xD5) << 3)
    else
        flags = matches(entry, 0x8F) | (matches(entry + 1, 0xA1) << 1)
              | (matches(entry + 2, 0xF7) << 2)
    end
    if flags ~= previous then
        output:write(string.format("matches %d %02X\n", field, flags))
        previous = flags
    end
    local expectedMarkers = variant == "two-uploads" and 2 or 1
    if not original and markers == expectedMarkers and (hook == "" or hookReturned) then
        stopField = math.min(stopField, field + 8)
    end
    if field == stopField then
        output:write(string.format("complete %d %02X\n", field, markers))
        output:close()
        emu.stop(0)
    end
end, emu.eventType.endFrame)
