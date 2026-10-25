# SPDX-License-Identifier: GPL-3.0-or-later
# Native Windows black-box qualification. Only generated desktop_release_smoke.py
# ROMs may be used: startup/input/frame counters are part of this test protocol.
param(
 [Parameter(Mandatory=$true)][string]$Executable,
 [Parameter(Mandatory=$true)][string]$Inspector,
 [Parameter(Mandatory=$true)][string]$RomOne,
 [Parameter(Mandatory=$true)][string]$RomTwo,
 [Parameter(Mandatory=$true)][string]$OutputDirectory
)
$ErrorActionPreference='Stop'
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class GbbReleaseWindow {
 [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h,uint m,UIntPtr w,IntPtr l);
 [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h,out uint p);
 [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h,out Rect r);
 [DllImport("user32.dll")] public static extern uint MapVirtualKey(uint key,uint mode);
 [DllImport("user32.dll")] public static extern IntPtr GetMenu(IntPtr h);
 [StructLayout(LayoutKind.Sequential)] public struct Rect { public int Left,Top,Right,Bottom; }
 public static string Geometry(IntPtr h) { Rect r; if(!GetWindowRect(h,out r))throw new Exception("GetWindowRect failed");return (r.Right-r.Left)+"x"+(r.Bottom-r.Top); }
 public static void Key(IntPtr h,uint key,bool down) { long bits=1|((long)MapVirtualKey(key,0)<<16); if(!down) bits|=0xc0000000L; if(!PostMessage(h,down?0x100u:0x101u,new UIntPtr(key),new IntPtr(bits)))throw new Exception("Key message failed"); }
}
'@
if(Test-Path -LiteralPath $OutputDirectory){throw 'Use a fresh output directory'}
foreach($name in @('Executable','Inspector','RomOne','RomTwo')){Set-Variable $name (Resolve-Path -LiteralPath (Get-Variable $name -ValueOnly)).ProviderPath}
New-Item -ItemType Directory $OutputDirectory | Out-Null
$out=(Resolve-Path $OutputDirectory).ProviderPath
Copy-Item $RomOne "$out\smoke-one.gb";Copy-Item $RomTwo "$out\smoke-two.gb"
$rom="$out\smoke-one.gb";$prefs="$out\prefs"
$rows=[ordered]@{environment='native Windows, native menu HWND messages, SDL dummy audio';executable_sha256=(Get-FileHash $Executable -Algorithm SHA256).Hash.ToLowerInvariant();rom_sha256=(Get-FileHash $rom -Algorithm SHA256).Hash.ToLowerInvariant();os=[Environment]::OSVersion.VersionString;physical_audio_verified=$false;failures=@();clean_exits=0}
$saved=@{};foreach($n in @('SDL_AUDIODRIVER','GBB_FRONTEND_TEST_DIRECTORY','GBB_FRAME_TIMING','GBB_FRAME_TIMING_FILE')){$saved[$n]=[Environment]::GetEnvironmentVariable($n,'Process')}
$env:SDL_AUDIODRIVER='dummy';$env:GBB_FRONTEND_TEST_DIRECTORY=$prefs;$env:GBB_FRAME_TIMING='1'
function Check($value,[string]$message){if(-not $value){throw $message}}
function OwnWindow {
 [uint32]$owner=0
 [void][GbbReleaseWindow]::GetWindowThreadProcessId($script:window,[ref]$owner)
 Check ($owner -eq $script:process.Id -and -not $script:process.HasExited) 'Window is no longer owned by the test process'
}
function Command([uint32]$command){OwnWindow;Check ([GbbReleaseWindow]::PostMessage($script:window,0x111,[UIntPtr]::new($command),[IntPtr]::Zero)) 'Menu command failed';Start-Sleep -Milliseconds 250}
function Key([uint32]$key,[bool]$down){OwnWindow;[GbbReleaseWindow]::Key($script:window,$key,$down)}
function Launch([string]$game,[string]$label){
 $env:GBB_FRAME_TIMING_FILE="$out\$label-frames.log"
 $script:label=$label
 $script:process=Start-Process $Executable -ArgumentList ('"{0}" --frontend-smoke-frames 1800' -f $game) -WorkingDirectory $out -PassThru -RedirectStandardOutput "$out\$label.stdout.log" -RedirectStandardError "$out\$label.stderr.log"
 $null=$script:process.Handle
 $end=[DateTime]::UtcNow.AddSeconds(25)
 do { $script:process.Refresh();Check (-not $script:process.HasExited) 'Application exited before opening its window';$script:window=$script:process.MainWindowHandle;if($script:window -ne [IntPtr]::Zero -and [GbbReleaseWindow]::GetMenu($script:window) -ne [IntPtr]::Zero){break};Start-Sleep -Milliseconds 100 } while([DateTime]::UtcNow -lt $end)
 Check ($script:window -ne [IntPtr]::Zero) 'No native window';Start-Sleep -Milliseconds 800
 $loaded=@($script:process.Modules | Where-Object {$_.ModuleName -match '^(msvcp140|vcruntime140(_1)?)\.dll$'} | ForEach-Object {$_.FileName})
 Check ($loaded.Count -ge 3) 'Required CRT modules missing from process'
 foreach($dll in $loaded){Check ((Split-Path $dll) -eq (Split-Path $Executable)) 'Process used a system CRT instead of the packaged runtime'}
 $rows.loaded_crt=$loaded
}
function Snapshot([string]$name,[string]$game=$rom){
 Command 0x8102
 $slot=Get-ChildItem "$prefs\states" -Filter '*.gbbs' | Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1
 Check ($null -ne $slot) 'No quick save created by native menu'
 $dest="$out\$name.gbbs";Copy-Item $slot.FullName $dest
 $text=& $Inspector $game $dest;Check ($LASTEXITCODE -eq 0) 'Snapshot inspection failed'
 $script:slot=$slot.FullName
 return ($text | ConvertFrom-Json)
}
function CloseClean([bool]$paused=$true){
 if($paused){Command 0x8105}
 Check ($script:process.WaitForExit(65000)) 'Bounded normal shutdown timed out'
 $script:process.WaitForExit();$script:process.Refresh();Check ($script:process.ExitCode -eq 0) 'Nonzero application exit'
 Check (Select-String "$out\$script:label-frames.log" -Pattern 'audio_available=1' -Quiet) 'Audio stream was not initialized'
 $rows.clean_exits++
}
try {
 Launch $rom 'first';Command 0x8105
 $initial=Snapshot 'paused-a';Start-Sleep -Milliseconds 500;$later=Snapshot 'paused-b'
 Check ($initial.cycles -eq $later.cycles -and $initial.version -eq 49) 'Pause or state version mismatch';$rows.initial=$initial
 Command 0x8105;Key 0x58 $true;Start-Sleep -Milliseconds 400;Key 0x58 $false;Start-Sleep -Milliseconds 250;Command 0x8105
 $inputState=Snapshot 'input';Check ($inputState.input -gt $initial.input -and $inputState.cycles -gt $initial.cycles) 'Owned ROM did not observe input/progression';$rows.input=$inputState
 Copy-Item "$out\paused-a.gbbs" $script:slot;Command 0x8103;$loaded=Snapshot 'loaded';Check ($loaded.cycles -eq $initial.cycles -and $loaded.input -eq $initial.input) 'Native state restore mismatch';$rows.loaded=$loaded
 Command 0x8105;Command 0x8106;Start-Sleep -Milliseconds 500;Command 0x8105;$reset=Snapshot 'reset';Check ($reset.startup -eq $initial.startup+1) 'Reset did not preserve live battery RAM';$rows.reset=$reset
 Command 0x8201
 $settings=Join-Path $prefs 'settings.ini';if(-not (Test-Path $settings)){$settings=Join-Path (Split-Path $Executable) 'settings.ini'};Check ((Get-Content $settings -Raw) -match '(?m)^palette\s*=\s*classic\s*$') 'Settings menu did not persist classic palette';$rows.settings_path=$settings
 $normal=[GbbReleaseWindow]::Geometry($script:window);Command 0x810d;Start-Sleep -Milliseconds 400;$full=[GbbReleaseWindow]::Geometry($script:window);Command 0x810d;Start-Sleep -Milliseconds 400;$restored=[GbbReleaseWindow]::Geometry($script:window)
 Check ($normal -ne $full -and $normal -eq $restored) 'Fullscreen/window restoration mismatch';$rows.geometry=@{normal=$normal;fullscreen=$full;restored=$restored}
 CloseClean
 Check ([IO.File]::ReadAllBytes("$out\smoke-one.sav")[0] -eq $reset.startup) 'Battery not flushed on shutdown'
 Launch $rom 'restart';Command 0x8105;$restart=Snapshot 'restart';Check ($restart.startup -eq $reset.startup+1 -and $restart.input -eq $reset.input) 'Battery not restored after process restart';Check ((Get-Content $settings -Raw) -match '(?m)^palette\s*=\s*classic\s*$') 'Settings lost after restart';$rows.restart=$restart;CloseClean
 Launch "$out\smoke-two.gb" 'second';CloseClean $false
 Launch $rom 'switch';Key 0x11 $true;Key 0x32 $true;Key 0x32 $false;Key 0x11 $false;Start-Sleep -Milliseconds 700;Command 0x8105;$switched=Snapshot 'switched' "$out\smoke-two.gb"
 Check (@(Get-ChildItem "$prefs\states" -Filter '*.gbbs').Count -eq 2) 'ROM switching did not create a separate state slot'
 Check ([IO.File]::ReadAllBytes("$out\smoke-one.sav")[0] -eq $restart.startup+1) 'ROM replacement did not flush the live cartridge'
 $rows.rom_replacement_battery_preserved=$true;$rows.switched=$switched;CloseClean
 $rows.audio_initialized_dummy=$true;$rows.native_quit_confirmation_verified=$false;$rows.result='passed'
} catch {
 $rows.failures+= $_.Exception.Message;$rows.result='failed';throw
} finally {
 $rows | ConvertTo-Json -Depth 8 | Set-Content "$out\report.json"
 if($script:process -and -not $script:process.HasExited){Stop-Process -Id $script:process.Id}
 foreach($entry in $saved.GetEnumerator()){[Environment]::SetEnvironmentVariable($entry.Key,$entry.Value,'Process')}
}
