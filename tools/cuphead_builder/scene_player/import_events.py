"""Read source timings, never copy animation assets into the repository."""
from pathlib import Path
import sys,math,UnityPy
data,target=map(Path,sys.argv[1:])
clips={}
for n in (8,12,20):
    env=UnityPy.load(str(data/f'sharedassets{n}.assets'))
    for obj in env.objects:
        if obj.type.name=='AnimationClip':
            name=obj.peek_name()
            if name.startswith(('anim_level_slime_', 'anim_level_veggies_','anim_player_')):
                clips[name[11:]]=obj.read_typetree()
def time(name,event=None):
    t=clips[name]
    if event:
        value,=[e['time'] for e in t['m_Events'] if e['functionName']==event]
    else:
        value=t['m_MuscleClip']['m_StopTime']
    assert 0<value<15
    return math.ceil(value*30-0.0001)
rows={'parryTime':[time('_parry')],
    'spitTime':[time('veggies_potato_shoot',e) for e in ('Shoot',None)],
    'beamTime':[time('veggies_carrot_attack_'+e) for e in ('start','end')],
    'slamTime':[time('slime_tombstone_smash_start')]+[time('slime_tombstone_smash',e) for e in ('DisableDamageReceiver','EnableDamageDealer','OnSmash','DisableDamageDealer','EnableDamageReceiver',None)],
    'moveTime':[time('slime_tombstone_move_left_start'),time('slime_tombstone_turn_left_to_right')]
}
for label in ('jump_squish_start','jump_squish_end','jump_squish_loop','punch_start','punch_start_turn','punch','punch_end'):
    rows['clip_'+label]=[time('slime_'+sz+'_slime_'+label) for sz in ('small','big')]
rows['motionPeriods']=[round(60*clips['_'+name]['m_MuscleClip']['m_StopTime']) for name in ('idle','run','jump','run_shoot_forward','run_shoot_diagonal_up','shoot_up_fire')]
target.write_text(''.join('static const int '+k+'[]={'+','.join(map(str,v))+'};\n' for k,v in rows.items()))
