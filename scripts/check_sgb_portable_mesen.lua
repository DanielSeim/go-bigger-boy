-- SPDX-License-Identifier: GPL-3.0-or-later
local frame = 0
local witness = os.getenv("GBB_MESEN_WITNESS")
local allRows = witness == "all-rows"
local hiddenRowAlias = witness == "hidden-row-alias"
local rowRecovery = witness == "row-recovery" or hiddenRowAlias
local soundReplay = witness == "sound-replay"
local apuTakeover = witness == "apu-takeover"
local replay = witness == "replay" or soundReplay
local reset = witness == "reset"
local checkpoints = {[25] = "startup", [140] = "cold", [200] = "pressed", [260] = "released"}
local settle = allRows and assert(tonumber(os.getenv("GBB_MESEN_SETTLE_FIELDS") or "279"))
local finalFrame = rowRecovery and 698 or allRows and settle + 180 or 260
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

if witness == "mask-replay" then
    local steps = {}
    local snapshotStep = assert(os.getenv("GBB_MESEN_MASK_SNAPSHOT"))
    local snapshotIndex
    for label, button in assert(os.getenv("GBB_MESEN_MASK_STEPS")):gmatch("([%w-]+):(%a+)") do
        steps[#steps + 1] = {label = label, button = button}
        if label == snapshotStep then snapshotIndex = #steps end
    end
    local coldField = 150
    local stepFields = 40
    assert(snapshotIndex and snapshotIndex < #steps)
    local savedField = coldField + snapshotIndex * stepFields
    local lastField = coldField + #steps * stepFields
    emu.addEventCallback(function()
        if frame < coldField or frame >= lastField then return end
        local position = frame - coldField
        local step = steps[position // stepFields + 1]
        if position % stepFields < 12 then
            emu.setInput({[step.button] = true}, 0)
        end
    end, emu.eventType.inputPolled)
    emu.addEventCallback(function(cpu)
        if cpu ~= emu.cpuType.snes then return end
        frame = frame + 1
        if frame > coldField and (frame - coldField) % stepFields == 0 then
            local label = steps[(frame - coldField) // stepFields].label
            saveFrame((replaying and "restored-" or "") .. label)
        end
        if frame == savedField and not replaying then
            onNextInstruction(function()
                snapshot = assert(emu.createSavestate())
            end)
        end
        if frame == lastField - 8 then
            timingStart = assert(emu.getState()["memoryManager.masterClock"])
        end
        if frame ~= lastField then return end
        if not replaying then
            onNextInstruction(function()
                replaying = true
                frame = savedField
                emu.loadSavestate(assert(snapshot))
            end)
            return
        end
        local clock = assert(emu.getState()["memoryManager.masterClock"])
        local timing = assert(io.open(outputDirectory .. "/frame-clocks.txt", "w"))
        timing:write(string.format("%d\n", clock - timingStart))
        timing:close()
        emu.stop(0)
    end, emu.eventType.endFrame)
    return
end

if witness == "counted-loop-replay" or witness == "pitch-slide-replay" then
    local armed, savedFrame, events, count = false, nil, nil, 0
    local pitchSlide = witness == "pitch-slide-replay"
    local tieSlide = os.getenv("GBB_MESEN_TIE_SLIDE") == "1"
    local oldestTarget = os.getenv("GBB_MESEN_REPEAT_FIELDS") ~= nil
    local reloadCount = oldestTarget and 3 or 2
    local callLoop = os.getenv("GBB_MESEN_CALL_BUDGET") == "1"
    local replayFields = callLoop and 1000 or pitchSlide and 40 or
        tonumber(os.getenv("GBB_MESEN_REPEAT_FIELDS")) or 24
    local historyEntries = tonumber(os.getenv("GBB_MESEN_REPEAT_HISTORY_ENTRIES"))
    local pitchLow, pitchHigh
    local function startTrace(label)
        soundClock = assert(emu.getState()["memoryManager.masterClock"])
        soundRegister = emu.read(0xF2, emu.memType.spcDebug) & 0x7F
        events = assert(io.open(outputDirectory .. "/counted-loop-" .. label .. ".csv", "w"))
        count = 0
    end
    local function saveScoreCheckpoint()
        armed = true
        onNextInstruction(function()
            local phaseAddress = tieSlide and 0x4BB2 or pitchSlide and 0x272D or callLoop and 0x90 or 0xB4
            local savedPhase = emu.read(phaseAddress, emu.memType.spcRam)
            if pitchSlide then
                assert(savedPhase == 6, "slide checkpoint missed the six-tick duration")
            elseif callLoop then
                assert(savedPhase == 63, "wrong finite call phase")
            else
                assert((historyEntries and (savedPhase == 0 or savedPhase == 3)) or
                    (not historyEntries and oldestTarget and savedPhase == 3) or
                    (not oldestTarget and (savedPhase == 1 or savedPhase == 2)), "wrong repeat phase")
            end
            local phase = assert(io.open(outputDirectory .. "/counted-loop-phase.txt", "w"))
            phase:write(string.format("%d\n", savedPhase))
            phase:close()
            if not pitchSlide and pitchLow and pitchHigh then
                -- A checkpoint can occur after pitch setup and before KON.
                -- Keep the values observed at the checkpoint for both runs.
                local pitch = assert(io.open(outputDirectory .. "/counted-loop-pitch.txt", "w"))
                pitch:write(string.format("%d,%d\n", pitchLow, pitchHigh))
                pitch:close()
            end
            savedFrame = frame
            snapshot = assert(emu.createSavestate())
            startTrace("original")
        end)
    end
    if tieSlide then
        emu.addMemoryCallback(function(_, value)
            if armed or value ~= 6 or emu.read(0x272D, emu.memType.spcRam) ~= 0
                or emu.read(0x3D, emu.memType.spcRam) == 0 then return end
            saveScoreCheckpoint()
        end, emu.callbackType.write, 0x4BB2, 0x4BB2, emu.cpuType.spc, emu.memType.spcMemory)
    elseif pitchSlide then
        emu.addMemoryCallback(function(_, value)
            if armed or value ~= 6 or emu.read(0x3D, emu.memType.spcRam) == 0 then return end
            saveScoreCheckpoint()
        end, emu.callbackType.write, 0x272D, 0x272D, emu.cpuType.spc, emu.memType.spcMemory)
    elseif callLoop then
        emu.addMemoryCallback(function(_, value)
            if armed or value ~= 1 or emu.read(0x3D, emu.memType.spcRam) == 0 then return end
            saveScoreCheckpoint()
        end, emu.callbackType.write, 0xEE, 0xEE, emu.cpuType.spc, emu.memType.spcMemory)
    elseif not historyEntries then
        emu.addMemoryCallback(function(_, value)
            if armed or value ~= reloadCount or emu.read(0x3D, emu.memType.spcRam) == 0 then return end
            saveScoreCheckpoint()
        end, emu.callbackType.write, 0xB4, 0xB4, emu.cpuType.spc, emu.memType.spcMemory)
    end
    emu.addMemoryCallback(function(address, value)
        if address == 0xF2 then
            soundRegister = value & 0x7F
            return
        end
        if soundRegister == nil then return end
        if soundRegister == 0x22 then pitchLow = value end
        if soundRegister == 0x23 then pitchHigh = value end
        -- Wait for the last note before the crossing, then let the next
        -- SNES frame callback arm the instruction callback on its own CPU.
        if historyEntries and not armed and soundRegister == 0x4C and value == 4
            and emu.read(0xB4, emu.memType.spcRam) == 0
            and emu.read(0x3D, emu.memType.spcRam) ~= 0
            and pitchLow == 0xF4 and pitchHigh == 0x09 then
            local marked = 0
            for pointer = 0x5B80, 0x5D7F do
                local bits = emu.read(pointer, emu.memType.spcRam)
                while bits ~= 0 do
                    bits = bits & (bits - 1)
                    marked = marked + 1
                end
            end
            armed = marked >= historyEntries
        end
        if not events then return end
        count = count + 1
        assert(count <= 16384, "counted loop replay exceeded its write bound")
        local clock = assert(emu.getState()["memoryManager.masterClock"])
        events:write(string.format("%d,%d,%d\n", clock - soundClock, soundRegister, value))
    end, emu.callbackType.write, 0xF2, 0xF3, emu.cpuType.spc, emu.memType.spcMemory)
    emu.addEventCallback(function(cpu)
        if cpu ~= emu.cpuType.snes then return end
        frame = frame + 1
        local lastFrame = replayFields > 260 and 2000 or historyEntries and 1600 or 1200
        assert(frame < lastFrame, "counted loop checkpoint was not reached")
        if historyEntries and armed and not savedFrame then saveScoreCheckpoint() end
        if not savedFrame then return end
        if frame == savedFrame + replayFields - 8 then timingStart = assert(emu.getState()["memoryManager.masterClock"]) end
        if frame ~= savedFrame + replayFields then return end
        events:close()
        events = nil
        if not replaying then
            onNextInstruction(function()
                replaying = true
                frame = savedFrame
                emu.loadSavestate(assert(snapshot))
                startTrace("restored")
            end)
            return
        end
        local clock = assert(emu.getState()["memoryManager.masterClock"])
        local timing = assert(io.open(outputDirectory .. "/frame-clocks.txt", "w"))
        timing:write(string.format("%d\n", clock - timingStart))
        timing:close()
        emu.stop(0)
    end, emu.eventType.endFrame)
    return
end

if witness == "promotion-replay" or witness == "cache-suffix-replay" then
    local suffixReplay = witness == "cache-suffix-replay"
    local armed, savedFrame, events, count = false, nil, nil, 0
    -- Early installation can reach the suffix during the 96 guest fields
    -- before the first play. Include both requests and their final notes.
    local replayFields = suffixReplay and 192 or 96
    local function startTrace(label)
        soundClock = assert(emu.getState()["memoryManager.masterClock"])
        soundRegister = emu.read(0xF2, emu.memType.spcDebug) & 0x7F
        events = assert(io.open(outputDirectory .. "/promotion-" .. label .. ".csv", "w"))
        events:write(string.format("0,%d,%d\n", 0x4F3F, emu.read(0x4F3F, emu.memType.spcRam)))
        count = 0
    end
    local function record(address, value)
        if not events then return end
        count = count + 1
        assert(count <= 4096, "promotion replay exceeded its write bound")
        local clock = assert(emu.getState()["memoryManager.masterClock"])
        events:write(string.format("%d,%d,%d\n", clock - soundClock, address, value))
    end
    local function armReplay()
        armed = true
        onNextInstruction(function()
            savedFrame = frame
            snapshot = assert(emu.createSavestate())
            startTrace("original")
        end)
    end
    emu.addMemoryCallback(function(_, value)
        local pc = assert(emu.getState()["spc.pc"])
        if pc < 0x4F00 or pc >= 0x4F3F then return end
        if not suffixReplay and not armed and value == 1
                and emu.read(0x041D, emu.memType.snesWorkRam) == 1 then armReplay() end
        record(0xF6, value)
    end, emu.callbackType.write, 0xF6, 0xF6, emu.cpuType.spc, emu.memType.spcMemory)
    if suffixReplay then
        -- Wait for the first page copied after the IPL restored the one
        -- overwritten page. The cursor write occurs before the copy ends.
        emu.addMemoryCallback(function(_, value)
            local pc = assert(emu.getState()["spc.pc"])
            if not armed and value == 2 and pc >= 0x4F00 and pc < 0x4F7D then armReplay() end
        end, emu.callbackType.write, 0x4F3F, 0x4F3F, emu.cpuType.spc, emu.memType.spcMemory)
    end
    emu.addMemoryCallback(function(address, value)
        if address == 0xF2 then
            soundRegister = value & 0x7F
        elseif soundRegister then
            record(soundRegister, value)
        end
    end, emu.callbackType.write, 0xF2, 0xF3, emu.cpuType.spc, emu.memType.spcMemory)
    emu.addEventCallback(function(cpu)
        if cpu ~= emu.cpuType.snes then return end
        frame = frame + 1
        assert(frame < 480, "promotion checkpoint was not reached")
        if not savedFrame then return end
        if frame == savedFrame + replayFields - 8 then timingStart = assert(emu.getState()["memoryManager.masterClock"]) end
        if frame ~= savedFrame + replayFields then return end
        events:close()
        events = nil
        if not replaying then
            onNextInstruction(function()
                replaying = true
                frame = savedFrame
                emu.loadSavestate(assert(snapshot))
                startTrace("restored")
            end)
            return
        end
        local clock = assert(emu.getState()["memoryManager.masterClock"])
        local timing = assert(io.open(outputDirectory .. "/frame-clocks.txt", "w"))
        timing:write(string.format("%d\n", clock - timingStart))
        timing:close()
        emu.stop(0)
    end, emu.eventType.endFrame)
    return
end

if witness == "pan-replay" or witness == "pan-boundary-replay"
        or witness == "solo-pan-replay" or witness == "mixed-pan-replay" then
    local boundary = witness == "pan-boundary-replay"
    local solo = witness == "solo-pan-replay"
    local mixed = witness == "mixed-pan-replay"
    local pitch = boundary and 760 or 1132
    local keyOn = (boundary or solo) and 4 or 12
    local observed = {[0x20] = true, [0x21] = true, [0x22] = true,
                      [0x23] = true, [0x4C] = true, [0x5C] = true}
    local values, savedValues = {}, {}
    local onsetLeft, onsetRight
    local armed, savedFrame, events, count = false, nil, nil, 0
    local function startTrace(label)
        soundClock = assert(emu.getState()["memoryManager.masterClock"])
        soundRegister = emu.read(0xF2, emu.memType.spcDebug) & 0x7F
        events = assert(io.open(outputDirectory .. "/pan-" .. label .. ".csv", "w"))
        if mixed then
            events:write(string.format("%d,%d,%d,%d\n", values[0x20], values[0x21],
                         onsetLeft, onsetRight))
        else
            events:write(string.format("%d,%d\n", values[0x20], values[0x21]))
        end
        count = 0
    end
    emu.addMemoryCallback(function(address, value)
        if address == 0xF2 then
            soundRegister = value & 0x7F
            return
        end
        if not observed[soundRegister] then return end
        values[soundRegister] = value
        -- Snapshot on the second note, before the 24-tick fade ends.
        if not armed and soundRegister == 0x4C and value == keyOn
                and values[0x22] == (pitch & 0xFF) and values[0x23] == (pitch >> 8)
                and values[0x20] and values[0x21] and values[0x20] < values[0x21] then
            armed = true
            onsetLeft, onsetRight = values[0x20], values[0x21]
            onNextInstruction(function()
                savedFrame = frame
                for register, sample in pairs(values) do savedValues[register] = sample end
                snapshot = assert(emu.createSavestate())
                startTrace("original")
            end)
        end
        if events then
            count = count + 1
            assert(count < 256, "pan replay exceeded its write bound")
            local now = assert(emu.getState()["memoryManager.masterClock"])
            events:write(string.format("%d,%d,%d,%d\n", now - soundClock, soundRegister,
                         value, soundRegister == 0x21 and values[0x20] or 0))
        end
    end, emu.callbackType.write, 0xF2, 0xF3, emu.cpuType.spc, emu.memType.spcMemory)
    emu.addEventCallback(function(cpu)
        if cpu ~= emu.cpuType.snes then return end
        frame = frame + 1
        assert(frame < 480, "assigned pan checkpoint was not reached")
        if not savedFrame then return end
        if frame == savedFrame + 16 then timingStart = assert(emu.getState()["memoryManager.masterClock"]) end
        if frame ~= savedFrame + 24 then return end
        events:close()
        events = nil
        if not replaying then
            onNextInstruction(function()
                replaying = true
                frame = savedFrame
                values = savedValues
                emu.loadSavestate(assert(snapshot))
                startTrace("restored")
            end)
            return
        end
        local clock = assert(emu.getState()["memoryManager.masterClock"])
        local timing = assert(io.open(outputDirectory .. "/frame-clocks.txt", "w"))
        timing:write(string.format("%d\n", clock - timingStart))
        timing:close()
        emu.stop(0)
    end, emu.eventType.endFrame)
    return
end

if witness == "echo-replay" then
    local phase = assert(os.getenv("GBB_MESEN_ECHO_PHASE"))
    local echoRegisters = {[0x0D] = true, [0x2C] = true, [0x3C] = true,
                           [0x4D] = true, [0x6C] = true, [0x7D] = true}
    local resizeSeen, armed, savedFrame = false, false, nil
    local events, count = nil, 0
    local function startTrace(label)
        soundClock = assert(emu.getState()["memoryManager.masterClock"])
        soundRegister = emu.read(0xF2, emu.memType.spcDebug) & 0x7F
        events = assert(io.open(outputDirectory .. "/echo-" .. label .. ".csv", "w"))
        count = 0
    end
    local function saveEchoState()
        armed = true
        onNextInstruction(function()
            savedFrame = frame
            snapshot = assert(emu.createSavestate())
            startTrace("original")
        end)
    end
    emu.addMemoryCallback(function(address, value)
        if address == 0xF2 then
            soundRegister = value
            return
        end
        if not echoRegisters[soundRegister] then return end
        -- Use the mix-timer transition below for phase evidence. The
        -- first FLG callback value can vary with SPC power-on RAM.
        if events and soundRegister ~= 0x6C then
            count = count + 1
            assert(count <= 256, "echo replay exceeded its write bound")
            local now = assert(emu.getState()["memoryManager.masterClock"])
            events:write(string.format("%d,%d,%d\n", now - soundClock, soundRegister, value))
        end
        if not armed and soundRegister == 0x7D and value == 4 then
            resizeSeen = true
            if phase == "guard" then saveEchoState() end
        end
    end, emu.callbackType.write, 0xF2, 0xF3, emu.cpuType.spc, emu.memType.spcMemory)
    -- $E7 starts at 23 for delay 4, with one tick already charged for
    -- enabling writes. It first decrements to 22 after the guard expires.
    local mixerTimer, firstMixerTick = 0xE7, 22
    emu.addMemoryCallback(function(_, value)
        if not resizeSeen or value ~= firstMixerTick then return end
        if phase == "guard" and events then
            local now = assert(emu.getState()["memoryManager.masterClock"])
            events:write(string.format("%d,%d,%d\n", now - soundClock, mixerTimer, value))
        elseif not armed then
            saveEchoState()
        end
    end, emu.callbackType.write, mixerTimer, mixerTimer, emu.cpuType.spc, emu.memType.spcMemory)
    emu.addEventCallback(function(cpu)
        if cpu ~= emu.cpuType.snes then return end
        frame = frame + 1
        assert(frame < 480, "echo resize checkpoint was not reached")
        if not savedFrame then return end
        if frame == savedFrame + 4 then timingStart = assert(emu.getState()["memoryManager.masterClock"]) end
        if frame ~= savedFrame + 12 then return end
        events:close()
        events = nil
        if not replaying then
            onNextInstruction(function()
                replaying = true
                frame = savedFrame
                emu.loadSavestate(assert(snapshot))
                startTrace("restored")
            end)
            return
        end
        local clock = assert(emu.getState()["memoryManager.masterClock"])
        local timing = assert(io.open(outputDirectory .. "/frame-clocks.txt", "w"))
        timing:write(string.format("%d\n", clock - timingStart))
        timing:close()
        emu.stop(0)
    end, emu.eventType.endFrame)
    return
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
    local lastHead
    local function recordAlias(_, value)
        if frame < 650 or frame >= finalFrame then return end
        local head = value & 0xFB
        if head == lastHead then return end
        local previous = lastHead
        lastHead = head
        if not previous or previous >> 3 < 15 or previous >> 3 > 17 or head >> 3 ~= 0 then return end
        local index = emu.read(2, wram)
        if index < 15 or index >= 18 then return end
        count = count + 1
        assert(count <= 1024, "row recovery trace exceeded its bound")
        local clock = assert(emu.getState()["memoryManager.masterClock"])
        rowOutput:write(string.format("alias,%d,%d,%d,%02X,%d\n", frame, clock, index, previous, head))
    end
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
            if hiddenRowAlias then
                local status = (bank << 16) | 0x6000
                emu.addMemoryCallback(recordAlias, emu.callbackType.read, status, status, emu.cpuType.snes, mem)
            end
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
        if frame > settle then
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
