-- SPDX-License-Identifier: GPL-3.0-or-later
local frame = 0
local witness = os.getenv("GBB_MESEN_WITNESS")
local allRows = witness == "all-rows"
local rowRecovery = witness == "row-recovery"
local soundReplay = witness == "sound-replay"
local apuTakeover = witness == "apu-takeover"
local replay = witness == "replay" or soundReplay
local reset = witness == "reset"
local checkpoints = {[25] = "startup", [140] = "cold", [200] = "pressed", [260] = "released"}
local finalFrame = rowRecovery and 698 or allRows and 459 or 260
local outputDirectory = assert(os.getenv("GBB_MESEN_CAPTURE"))
local iplPath = os.getenv("GBB_MESEN_OPEN_IPL")
local timingStart
local snapshot
local replaying = false
local resetRequested = false
local resetObserved = false
local soundOutput
local soundClock
local soundRegister
local liveSoundProof = false
local rowOutput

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

-- Snapshot and restore must run inside an instruction callback. Arm
-- the callback only at a checkpoint to avoid tracing ordinary play.
local function onNextInstruction(action)
    local event = emu.callbackType.exec
    local cpu = emu.cpuType.snes
    local memory = emu.memType.snesMemory
    local first, last = 0x800000, 0xFFFFFF
    local reference
    reference = emu.addMemoryCallback(function()
        emu.removeMemoryCallback(reference, event, first, last, cpu, memory)
        action()
    end, event, first, last, cpu, memory)
end

if reset then
    emu.addEventCallback(function(cpu)
        if cpu ~= emu.cpuType.snes or not resetRequested then return end
        frame = 0
        resetObserved = true
        local proof = assert(io.open(outputDirectory .. "/reset-event.txt", "w"))
        proof:write("SNES\n")
        proof:close()
    end, emu.eventType.reset)
end

if soundReplay then
    emu.addMemoryCallback(function(address, value)
        if address == 0xF2 then
            soundRegister = value
        elseif soundRegister and soundRegister < 0x80 then
            if frame >= 120 and frame < 140 and soundRegister == 0x4C and value & 0x20 ~= 0 then
                liveSoundProof = true
            end
            if soundOutput then
                local now = assert(emu.getState()["memoryManager.masterClock"])
                soundOutput:write(string.format("%d,%d,%d\n", now - soundClock, soundRegister, value))
            end
        end
    end, emu.callbackType.write, 0xF2, 0xF3, emu.cpuType.spc, emu.memType.spcMemory)
end

if apuTakeover then
    local ports = assert(io.open(outputDirectory .. "/apu-ports.csv", "w"))
    local count = 0
    local markers = {[0xF4] = {[0xAA] = true}, [0xF5] = {[0xBB] = true},
                     [0xF6] = {[0x3C] = true, [0xC3] = true, [0x5D] = true, [0xD5] = true},
                     [0xF7] = {[0xA1] = true, [0xA2] = true, [0xB1] = true, [0xB2] = true}}
    emu.addMemoryCallback(function(address, value)
        if not markers[address][value] then return end
        count = count + 1
        assert(count <= 512, "APU port marker limit")
        local clock = assert(emu.getState()["memoryManager.masterClock"])
        ports:write(string.format("%d,%d,%d\n", clock, address, value))
        ports:flush()
    end, emu.callbackType.write, 0xF4, 0xF7, emu.cpuType.spc, emu.memType.spcMemory)
end

local function beginSoundCapture(label)
    if not soundReplay then return end
    assert(liveSoundProof, "sustained effect did not begin before the checkpoint")
    soundClock = assert(emu.getState()["memoryManager.masterClock"])
    soundRegister = emu.read(0xF2, emu.memType.spcDebug)
    soundOutput = assert(io.open(outputDirectory .. "/sound-" .. label .. ".csv", "w"))
end

if rowRecovery then
    rowOutput = assert(io.open(outputDirectory .. "/row-recovery.csv", "w"))
    local mem = emu.memType.snesMemory
    local wram = emu.memType.snesWorkRam
    local count = 0
    local function recordRowDma(_, value)
        if frame < 650 or frame >= finalFrame or value ~= 1 then return end
        if emu.read(0x4305, mem) ~= 0x40 or emu.read(0x4306, mem) ~= 1 then return end
        count = count + 1
        assert(count <= 1024, "row recovery trace exceeded its bound")
        local clock = assert(emu.getState()["memoryManager.masterClock"])
        rowOutput:write(string.format("row,%d,%d,%d,%02X,%d\n", frame, clock,
            emu.read(2, wram), emu.read(1, wram) & 0xFB, emu.read(0, wram) & 3))
    end
    for bank = 0, 0xBF do
        if bank < 0x40 or bank >= 0x80 then
            local dma = (bank << 16) | 0x420B
            emu.addMemoryCallback(recordRowDma, emu.callbackType.write, dma, dma, emu.cpuType.snes, mem)
        end
    end
end

if not allRows and not apuTakeover and not rowRecovery then
    emu.addEventCallback(function()
        if soundReplay then
            emu.setInput({right = frame >= 120 and frame < 130,
                          left = frame >= 150 and frame < 200,
                          down = frame >= 210 and frame < 220}, 0)
        else
            emu.setInput({a = frame >= 140 and frame < 200}, 0)
        end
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
    elseif not apuTakeover and not rowRecovery and checkpoints[frame] then
        local prefix = replaying and "replay-" or resetObserved and "reset/" or ""
        saveFrame(prefix .. checkpoints[frame])
    end
    if replay and frame == 140 and not replaying then
        onNextInstruction(function()
            snapshot = assert(emu.createSavestate())
            beginSoundCapture("original")
        end)
    end
    if frame == finalFrame then
        if rowOutput then
            rowOutput:write("complete,", frame, "\n")
            rowOutput:close()
        end
        if soundOutput then
            soundOutput:close()
            soundOutput = nil
        end
        if reset and not resetRequested then
            resetRequested = true
            emu.reset()
            return
        end
        if replay and not replaying then
            onNextInstruction(function()
                replaying = true
                frame = 140
                emu.loadSavestate(assert(snapshot))
                beginSoundCapture("restored")
            end)
            return
        end
        local clock = assert(emu.getState()["memoryManager.masterClock"])
        local timing = assert(io.open(outputDirectory .. "/frame-clocks.txt", "w"))
        timing:write(string.format("%d\n", clock - timingStart))
        timing:close()
        emu.stop(0)
    end
end, emu.eventType.endFrame)
