#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Black-box desktop save/input/reset smoke, using only generated owned ROMs.

Run inside Xvfb with an EWMH window manager. Requires xdotool and either a
prebuilt state inspector or a native C++17 compiler and the tested core library.
Dummy audio tests initialization, not physical sound. Output must be a fresh
directory; never point it at a user's save folder.
"""
from pathlib import Path
import argparse
import subprocess as s
import os,time,json,shutil,sys,re
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--executable',type=Path,required=True)
inspector_options=p.add_mutually_exclusive_group(required=True)
inspector_options.add_argument('--core-library',type=Path)
inspector_options.add_argument('--state-inspector',type=Path,
                               help='prebuilt inspector for a clean runtime without a compiler')
p.add_argument('--output',type=Path,required=True)
a=p.parse_args()
r=a.output.resolve();r.mkdir(parents=True,exist_ok=False);out=r
exe=a.executable.resolve();prefs=out/'prefs';prefs.mkdir()
sys.path.insert(0,str(ROOT/'scripts'))
from gb_hardware_rom import LOGO,checksums
class Code:
 def __init__(self):self.b=bytearray();self.labels={};self.fix=[]
 def emit(self,*v):self.b.extend(v)
 def label(self,n):self.labels[n]=0x150+len(self.b)
 def jr(self,op,n):self.emit(op,0);self.fix.append((len(self.b)-1,n))
 def end(self):
  for p,n in self.fix:
   delta=self.labels[n]-(0x150+p+1);assert -128<=delta<128;self.b[p]=delta&255
  return self.b
for title,name in [('RC SMOKE ONE','smoke-one.gb'),('RC SMOKE TWO','smoke-two.gb')]:
 c=Code();c.emit(0xf3,0x31,0xfe,0xff,0xaf,0xe0,0x40,0xea,0xff,0xff,0xe0,0x0f,0x3e,0x0a,0xea,0,0)
 # Startup count persists in battery RAM. Input/frame counters are initialized only when erased.
 c.emit(0x21,0,0xa0,0x7e,0xfe,0xff);c.jr(0x20,'start_known');c.emit(0xaf);c.label('start_known');c.emit(0x3c,0x77)
 for i in [1,2]:
  c.emit(0x21,i,0xa0,0x7e,0xfe,0xff);c.jr(0x20,'known'+str(i));c.emit(0xaf,0x77);c.label('known'+str(i))
 c.emit(0x21,0,0x80,0x06,16);c.label('tile');c.emit(0x3e,0x55,0x22,0x05);c.jr(0x20,'tile')
 c.emit(0x21,0,0x98,0x01,0,4);c.label('map');c.emit(0xaf,0x22,0x0b,0x78,0xb1);c.jr(0x20,'map')
 for reg,value in [(0x47,0xe4),(0x42,0),(0x43,0),(0x26,0x80),(0x24,0x77),(0x25,0x11),(0x11,0x80),(0x12,0xf2),(0x13,0x80),(0x14,0x87),(0x40,0x91)]:c.emit(0x3e,value,0xe0,reg)
 c.label('frame');c.emit(0xf0,0x44,0xfe,0x90);c.jr(0x38,'frame')
 c.emit(0x21,2,0xa0,0x34,0x7e,0xe0,0x43,0x3e,0x10,0xe0,0,0xf0,0,0xe6,1);c.jr(0x20,'noinput')
 c.emit(0x21,1,0xa0,0x34,0x3e,0x1b,0xe0,0x47);c.label('noinput')
 c.label('visible');c.emit(0xf0,0x44,0xfe,0x90);c.jr(0x30,'visible');c.jr(0x18,'frame')
 image=bytearray(32768);image[0x100:0x104]=bytes.fromhex('c3 50 01 00');image[0x104:0x134]=LOGO;image[0x134:0x134+len(title)]=title.encode();image[0x147]=3;image[0x149]=2;image[0x150:0x150+len(c.end())]=c.end();image=checksums(image);(out/name).write_bytes(image)


inspector=a.state_inspector.resolve() if a.state_inspector else r/'inspect_state'
if not a.state_inspector:
 s.run(['c++','-std=c++17','-O2','-I'+str(ROOT/'include'),str(ROOT/'tests/support/desktop_release_state.cpp'),str(a.core_library.resolve()),'-pthread','-o',str(inspector)],check=True)
env=dict(os.environ,SDL_AUDIODRIVER='dummy',SDL_RENDER_DRIVER='software',GBB_FRONTEND_TEST_DIRECTORY=str(prefs),GBB_FRAME_TIMING='1',GBB_FRAME_TIMING_FILE=str(out/'frames.log'))
def xd(*args):return s.check_output(['xdotool',*map(str,args)],text=True,stderr=s.DEVNULL).strip()
def waitfor(fn,seconds=15):
 end=time.monotonic()+seconds
 while time.monotonic()<end:
  v=fn()
  if v:return v
  time.sleep(.1)
 raise RuntimeError('Timed out waiting for GUI evidence')
def launch(rom,label):
 log=open(out/(label+'.log'),'w');p=s.Popen([str(exe),str(rom),'--frontend-smoke-frames','600'],env=env,stdout=log,stderr=s.STDOUT)
 def find():
  if p.poll() is not None:raise RuntimeError('app exited: '+(out/(label+'.log')).read_text())
  q=s.run(['xdotool','search','--onlyvisible','--pid',str(p.pid),'--name','Go Bigger Boy'],capture_output=True,text=True)
  # AppImage launcher forks, so fall back to visible title when PID search is empty.
  if not q.stdout:q=s.run(['xdotool','search','--onlyvisible','--name','Go Bigger Boy'],capture_output=True,text=True)
  return q.stdout.splitlines()[-1] if q.stdout else None
 w=waitfor(find);xd('windowfocus',w);time.sleep(1);return p,w,log
def key(w,k):
 xd('windowfocus',w);xd('key','--clearmodifiers',k);time.sleep(.25)
def snap(w,name):
 key(w,'F5');files=list((prefs/'states').glob('*.gbbs'));assert files,'UI save did not create a quick state'
 p=max(files,key=lambda p:p.stat().st_mtime_ns);saved=out/(name+'.gbbs');shutil.copy2(p,saved)
 v=json.loads(s.check_output([str(inspector),str(r/'smoke-one.gb'),str(saved)],text=True));return p,saved,v
def close(p,w,log,paused=True):
 # Existing bounded frontend mode exits through normal cleanup after 600
 # presented frames. Native confirmation dialogs need a real desktop/window
 # manager and are deliberately not claimed as tested by this Xvfb driver.
 if paused:key(w,'space')
 code=p.wait(timeout=30)
 log.close();assert code==0,code
 assert 'audio_available=1' in Path(log.name).read_text(), 'dummy audio stream did not initialize'

rows={};failures=[];rom=r/'smoke-one.gb'
p,w,log=launch(rom,'one-first');key(w,'space');slot,a,va=snap(w,'paused-a');time.sleep(.6);_,b,vb=snap(w,'paused-b');assert va['cycles']==vb['cycles'] and va['version']==49
rows['pause_stops_guest_cycles']=True;rows['initial']=va
key(w,'space');xd('keydown','--window',w,'x');time.sleep(.35);xd('keyup','--window',w,'x');time.sleep(.4);key(w,'space');_,c,vc=snap(w,'after-input');assert vc['input']>va['input'] and vc['cycles']>va['cycles'];rows['input']=vc
slot.write_bytes(a.read_bytes());key(w,'F8');_,d,vd=snap(w,'loaded');assert vd['cycles']==va['cycles'] and vd['input']==va['input'];rows['state_restore']=vd
key(w,'space');key(w,'ctrl+r');time.sleep(.6);key(w,'space');_,e,ve=snap(w,'reset');assert ve['startup']==va['startup']+1;rows['reset']=ve
# Inspect the real installed settings location; AppImage launchers may fork.
def palette_file(window):
 preferred=prefs/'settings.ini'
 if preferred.is_file():return preferred
 pid=xd('getwindowpid',window);directory=Path(os.readlink('/proc/'+pid+'/exe')).parent
 if directory.name=='bin':directory=directory.parent
 return directory/'settings.ini'
def palette(window):
 text=palette_file(window).read_text()
 return re.findall(r'^palette\s*=\s*(\S+)',text,re.M)[-1]
def geometry(window):
 fields=dict(line.split('=',1) for line in xd('getwindowgeometry','--shell',window).splitlines())
 return [int(fields['WIDTH']),int(fields['HEIGHT'])]
key(w,'ctrl+p')
for _ in range(5):key(w,'Left')
key(w,'Right');key(w,'Return');selected_palette=palette(w);assert selected_palette=='classic'
rows['selected_palette']=selected_palette
normal=geometry(w);key(w,'F11');full=geometry(w);key(w,'F11');restored=geometry(w)
if not(full!=normal and restored==normal):
 failures.append('fullscreen geometry contract failed: '+str((normal,full,restored)))
rows['display_geometries']=dict(normal=normal,fullscreen=full,restored=restored)
close(p,w,log);battery=rom.with_suffix('.sav').read_bytes();assert battery[0]==ve['startup'];rows['battery_after_exit']=list(battery[:3])
p,w,log=launch(rom,'one-restart');rows['restarted_palette']=palette(w);assert palette(w)==selected_palette,'palette setting was lost across application restart';key(w,'space');_,f,vf=snap(w,'restart');assert vf['startup']==ve['startup']+1 and vf['input']==ve['input'];rows['restart']=vf;close(p,w,log)
# Seed a second recent ROM by an ordinary application launch, then switch via Ctrl+2.
p,w,log=launch(r/'smoke-two.gb','two');time.sleep(.3);close(p,w,log,paused=False)
p,w,log=launch(rom,'switch');key(w,'ctrl+2');time.sleep(.8);key(w,'space');key(w,'F5');time.sleep(.4);files=list((prefs/'states').glob('*.gbbs'));assert len(files)==2;rows['rom_switch_two_state_slots']=True;close(p,w,log)
rows['audio_initialized_dummy']=True;rows['physical_audio_verified']=False;rows['environment']='Xvfb, SDL software renderer, dummy audio';rows['executable']=str(exe);rows['clean_exits']=4;rows['shutdown']='normal bounded frontend completion';rows['native_quit_confirmation_verified']=False
rows['failures']=failures
(out/'report.json').write_text(json.dumps(rows,indent=2)+'\n');print(json.dumps(rows,indent=2))
raise SystemExit(1 if failures else 0)
