import UnityPy,sys,subprocess
from fmod_toolkit import fmod
from threading import Lock
f=fmod.pyfmodex
system=f.System()
system.output=f.enums.OUTPUTTYPE.NOSOUND_NRT
system.init(8,f.flags.INIT_FLAGS.NORMAL,None)
lock=Lock()
fmod.get_pyfmodex_system_instance=lambda channels,flags:(system,lock)
from pathlib import Path
root,dst=map(Path,sys.argv[1:])
for i,name in enumerate(('bgm_title_screen','bgm_map_world_1','bgm_level_veggies','mus_slime')):
    env=UnityPy.load(str(root/('music_'+name)))
    clips=[o.read() for o in env.objects if o.type.name=='AudioClip']
    clip=max(clips,key=lambda c:c.m_Length)
    print(i,len(clips),clip.m_Length,flush=True)
    pcm=max(clip.samples.values(),key=len)
    subprocess.run(['ffmpeg','-loglevel','error','-y','-i','pipe:0','-ac','1','-ar','22050','-f','s16le',str(dst/f'track{i}.pcm')],input=pcm,check=True)
