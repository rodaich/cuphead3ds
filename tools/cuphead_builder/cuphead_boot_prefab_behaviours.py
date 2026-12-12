"""Private original native MonoBehaviour header state for the startup prefab."""
from .cuphead_original_boot_scene import file_sha
from .cuphead_stage_graph import script_header
from .cuphead_startup_prefab_source import need


def source_enabled(owners,resources,data):
    components=[comp for owner in owners for comp in owner["components"]]
    scripts=[(i,tuple(comp["scope"])) for i,comp in enumerate(components) if comp["kind"]=="MonoBehaviour"]
    need(0<len(scripts)<=256,"boot_behaviour_source_capacity")
    paths={scope[0]:resources.reader(scope)[0] for _,scope in scripts}
    need(all(path==data/name and path.is_file() and not path.is_symlink()
             for name,path in paths.items()),"boot_behaviour_source_path")
    digests={name:file_sha(path) for name,path in paths.items()}
    rows=[]
    for slot,scope in scripts:
        path,reader=resources.reader(scope)
        need(path==paths[scope[0]] and reader.type.name=="MonoBehaviour","boot_behaviour_source_type")
        enabled=script_header(reader).get("m_Enabled")
        need(type(enabled) in (int,bool) and enabled in (0,1),"boot_behaviour_enabled_unverified")
        rows.append((slot,int(enabled)))
    need(all(file_sha(path)==digests[name] for name,path in paths.items()),"boot_behaviour_source_changed")
    return rows


def bind(prefab,abi):
    flat=[c for owner in prefab["owners"] for c in owner["components"]]
    expected=[i for i,c in enumerate(flat) if c["kind"]=="MonoBehaviour"]
    receipt=prefab.get("authored_behaviour_enabled")
    need(len(flat)==len(abi["components"]) and isinstance(receipt,(list,tuple)) and
         len(receipt)==len(expected) and 0<len(receipt)<=256,"boot_behaviour_incomplete")
    rows=[]
    for expected_slot,row in zip(expected,receipt):
        slot,enabled=row
        need(type(slot) is int and slot==expected_slot and type(enabled) is int and enabled in (0,1),
             "boot_behaviour_enabled_slot")
        _,tag,_=abi["components"][slot]
        need(0x02000000<tag<0x02f00000,"boot_behaviour_wrong_component_tag")
        rows.append((slot,tag,enabled))
    return len(flat),tuple(rows)


def emit(bound):
    count,rows=bound
    table=",\n".join(f"    {{{slot}u,0x{tag:08x}u,{enabled}u}}" for slot,tag,enabled in rows)
    return f'''
#include "cuphead_boot_prefab_abi.h"
#include "cuphead_unity_objects.h"
static const uint32_t cup_boot_prefab_authored_behaviours[][3]={{
{table}
}};

int cup_boot_prefab_restore_source_behaviours(uint32_t generation,
    unsigned char *const *components,uint32_t count)
{{
    if (!components || count!={count}u)
        return 0;
    CupAuthoredBehaviour rows[{len(rows)}u];
    for (uint32_t i=0;i<{len(rows)}u;++i) {{
        const uint32_t *r=cup_boot_prefab_authored_behaviours[i];
        rows[i]=(CupAuthoredBehaviour){{components[r[0]],r[1],r[2]}};
    }}
    return cup_u_restore_authored_behaviour_batch(generation,rows,{len(rows)}u);
}}
'''
