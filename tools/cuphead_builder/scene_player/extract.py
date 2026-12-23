"""Convert private Unity 2017 scene plans and animation meshes to raster input."""
import sys,re,struct
from pathlib import Path
import UnityPy
from tools.cuphead_builder.cuphead_stage_atlas import render_key,atlas_rows
from tools.cuphead_builder.cuphead_sprite_mesh import read_sprite_mesh
from tools.cuphead_builder.cuphead_stage_sprites import plan

data,work=map(Path,sys.argv[1:3])
bundles=data/'StreamingAssets'/'AssetBundles'
groups=['cuphead_title_screen','cuphead_idle','cuphead_run','cuphead_jump','cuphead_shoot_straight','veggie_potato_idle','veggie_potato_shoot','slime_jump','slime_punch','veggie_onion_idle','veggie_onion_cry','veggie_carrot_idle','veggie_carrot_shoot_eyes','lg_slime_jump','lg_slime_punch','slime_tomb_lt_move','slime_tomb_smash','cuphead_dash','veggie_potato_shot','veggie_carrot_bomb_small','world1_icon_veggie','world1_icon_slime','arms_veggie_onion_idle','cuphead_parry','cuphead_parry_pink','cuphead_run_shoot','cuphead_run_shoot_diagonal_up','cuphead_shoot_up']
health=['hud_hp_dead','hud_hp_1_flash_0001','hud_hp_1_flash_0002','hud_hp_2','hud_hp_3']
groups.append('reserved_health_group')
groups.extend('cuphead_world_map_'+d+'_'+a for a in ('idle','walk') for d in ('down','diag_down','side','diag_up','up'))
items={}
for level in (1,3,12,20):
    scene=plan(data,str(level),bundle_root=bundles)
    if scene['scene']['build_index']!=level or scene['summary']['unresolved']:raise ValueError('scene')
    for idx,r in enumerate(scene['renderers']):
        s=r.get('sprite')
        if not s or not r['appearance']['m_Enabled']:continue
        tag=s['texture'][0]
        if level==3 and ('world_2' in tag or idx in (95,101)):continue
        if level==1 and idx!=0 or tag=='atlas_lightray':continue
        items.setdefault(tag,[]).append((level,r))
for level in (1,3,8,12,20):
    env=UnityPy.load(str(data/f'sharedassets{level}.assets'))
    for o in env.objects:
        if o.type.name!='Sprite':continue
        if level==8 and o.peek_name() in health:
            t=o.read_typetree()
            items.setdefault('atlas_hud',[]).append((128,health.index(o.peek_name()),render_key(t['m_RenderDataKey']),read_sprite_mesh(o)))
            continue
        m=re.fullmatch(r'(.+)_(\d+)',o.peek_name() or '')
        if not m or m[1] not in groups:continue
        t=o.read_typetree()
        tag='atlas_'+t['m_AtlasTags'][0].lower()
        if level==1 and tag!='atlas_title':continue
        items.setdefault(tag,[]).append((100+groups.index(m[1]),int(m[2]),render_key(t['m_RenderDataKey']),read_sprite_mesh(o)))
out=(work/'geo').open('w')
for tag,rows in items.items():
    if not re.fullmatch('atlas_[a-z_0-9]+',tag):raise ValueError(tag)
    env=UnityPy.load(str(data/'sharedassets8.assets' if tag=='atlas_hud' else bundles/tag))
    byid={o.path_id:o for o in env.objects}
    atlas={k:v for o in env.objects if o.type.name=='SpriteAtlas' and (tag!='atlas_hud' or o.peek_name()=='HUD') for k,v in atlas_rows(o.read_typetree())}
    used={}
    print(tag,len(rows),flush=True)
    for entry in rows:
        group=entry[0]
        if group<100:
            r=entry[1];s=r['sprite'];a=r['appearance'];order=a['m_SortingOrder']
            mesh=r['mesh'];tid=s['texture'][2];rect=s['texture_rect'];bits=s['settings_raw'];tr=r['transforms']
        else:
            _,order,key,mesh=entry;s=atlas[key];tid=s['texture']['m_PathID'];rect=s['textureRect'];bits=s['settingsRaw'];tr=[];a={}
        if tid not in used:
            tex=byid[tid].read().image
            assert tex.mode=='RGBA'
            used[tid]=tag+str(tid)
            (work/used[tid]).write_bytes(struct.pack('<II',*tex.size)+tex.tobytes())
            del tex
        u=s['uvTransform']; rot=(bits>>2)&15
        assert rot in (0,1,2,3)
        pos=mesh['positions'];tri=sum(mesh['submesh_triangles'],[])
        print(group,order,used[tid],len(pos),len(tri),file=out)
        for x,y,z in pos:
            tx=x*u['x']+u['y'];ty=y*u['z']+u['w']
            if rot&1:tx=2*rect['x']+rect['width']-tx
            if rot&2:ty=2*rect['y']+rect['height']-ty
            if a.get('m_FlipX'):x=-x
            if a.get('m_FlipY'):y=-y
            for t in tr:
                p=t['position'];q=t['rotation'];sc=t['scale']
                x*=sc['x'];y*=sc['y']
                x,y=(1-2*(q['y']**2+q['z']**2))*x+2*(q['x']*q['y']-q['z']*q['w'])*y+p['x'],2*(q['x']*q['y']+q['z']*q['w'])*x+(1-2*(q['x']**2+q['z']**2))*y+p['y']
            scale=10.35 if group==3 else 40.0 if group==128 else 14 if group>=129 else 10.35 if group in (120,121) else .3125
            print(x*scale,-y*scale,tx,ty,file=out)
        for t in tri:print(*t,file=out)
out.close()
