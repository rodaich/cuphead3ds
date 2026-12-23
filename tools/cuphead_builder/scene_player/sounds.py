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
import struct
# Index order is the effect ABI shared with player.c.
names="""Menu_Move Menu_Ready sfx_WorldMap_LevelSelect_DiffucultySettings_Appear sfx_WorldMap_LevelSelect_StartLevel
sfx_player_map_walk_0001 sfx_player_map_walk_0002 sfx_player_jump_01 sfx_player_dash_01 sfx_player_hit_01 sfx_player_death_01 sfx_player_parry_slap_01 sfx_player_default_fire_start_01 sfx_player_shoot_hit_01
sfx_level_veggies_Potato_RiseGround sfx_level_veggies_Potato_Spit_01 sfx_level_veggies_Potato_Spit_Worm_01 sfx_level_veggies_Onion_Rise sfx_level_veggies_Onion_Teardrop_01 sfx_level_veggies_Carrot_Rise sfx_level_veggies_Carrot_MindMeld_BeamFire_01 sfx_level_veggies_carrot_projectile_death
sfx_slime_small_intro_anim sfx_slime_small_jump_01 sfx_slime_small_land_01 sfx_slime_small_stretch_punch_01 sfx_slime_small_transform sfx_slime_big_jump_01 sfx_slime_big_land_01 sfx_slime_big_punch_01 sfx_slime_tombstone_drop_onto_slime sfx_slime_tombstone_splat_01 sfx_slime_tombstone_death sfx_level_veggies_Carrot_Die sfx_level_explosion_boss_death_0001""".split()
bank={}
for file in ('resources','sharedassets3','sharedassets8','sharedassets12','sharedassets20'):
    env=UnityPy.load(str(root/(file+'.assets')))
    for obj in env.objects:
        if obj.type.name!='AudioClip' or obj.peek_name() not in names:continue
        clip=obj.read()
        wave=max(clip.samples.values(),key=len)
        bank[clip.m_Name]=subprocess.check_output(['ffmpeg','-loglevel','error','-i','pipe:0','-ac','1','-ar','22050','-f','s16le','pipe:1'],input=wave)
assert set(names)==set(bank),set(names)-set(bank)
with (dst/'sounds.bin').open('wb') as out:
    out.write(struct.pack('<I',len(names)))
    for name in names:
        data=bank[name]
        assert 0<len(data)<400000
        out.write(struct.pack('<I',len(data)))
        out.write(data)
print(len(names),sum(map(len,bank.values())))
