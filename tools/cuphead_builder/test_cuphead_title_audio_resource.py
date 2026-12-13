"""Non-generic original Resources.Load identity and component lineage."""
import os
from pathlib import Path
from types import SimpleNamespace
import unittest

from tools.cuphead_builder import cuphead_title_audio_resource as m


def edge(name,kind,pid,*,source=None):
    return {"field":name,"status":"resolved_external" if source else "resolved_local",
            "target_type":kind,"path_id":pid,"target_file":source}


class Assets:
    def __init__(self,kind="MonoBehaviour",script="StartScreenAudio",namespace=""):
        self.kind=kind
        self.script=script
        self.namespace=namespace
        self.calls=[]
        self.resolver=SimpleNamespace(load_node=self.load)

    def resolve_pointer(self,source,ptr):
        self.calls.append("resolve")
        return {"status":"resolved_external","target_type":self.kind,
                "target_file":"resources.assets","path_id":5}

    def load(self,source,pid):
        assert (source,pid)==("resources.assets",5)
        return {"type":"MonoBehaviour","references":iter([
            edge("/m_GameObject","GameObject",7),
            edge("/m_Script","MonoScript",11,source="globalgamemanagers.assets")])}

    def read(self,scope):
        assert scope==("globalgamemanagers.assets",11)
        return {"m_AssemblyName":"Assembly-CSharp","m_Namespace":self.namespace,"m_ClassName":self.script}


class TitleAudioSourceTests(unittest.TestCase):
    def test_resolves_exact_component_and_scoped_script(self):
        r=Assets()
        self.assertEqual(m.resolve_component(r,("globalgamemanagers",1),{}),
                         (("resources.assets",5),("resources.assets",7),("globalgamemanagers.assets",11)))
        self.assertEqual(r.calls,["resolve"])

    def test_does_not_convert_gameobject_or_accept_similarly_named_script(self):
        for r,reason in [(Assets("GameObject"),"resource_serialized_game_object"),
                         (Assets("Texture2D"),"resource_serialized_other_type"),
                         (Assets(script="AudioNoiseHandler"),"component_script"),
                         (Assets(namespace="Decoy"),"component_script")]:
            with self.assertRaisesRegex(m.TitleAudioSourceError,reason):
                m.resolve_component(r,("globalgamemanagers",1),{})
            self.assertEqual(r.calls,["resolve"])

    def test_unresolved_pointer_failures_are_fixed_and_never_leak_source_values(self):
        for status,reason,phase in [
            ("null",None,"resource_pointer_null"),
            ("invalid_file_id",None,"resource_file_index_invalid"),
            ("unresolved_local",None,"resource_local_target_missing"),
            ("unresolved_external","unverified_external_guid_or_type","resource_external_identity_unverified"),
            ("unresolved_external","missing_external_path_id","resource_external_target_missing"),
            ("unresolved_external","some private path","resource_external_unresolved"),
        ]:
            def reject(*args):
                return {"status":status,"reason":reason,"target_type":"MonoBehaviour","path_id":5}
            r=Assets()
            r.resolve_pointer=reject
            with self.assertRaisesRegex(m.TitleAudioSourceError,"^"+phase+"$"):
                m.resolve_component(r,("globalgamemanagers",1),{})

    def test_original_start_cil_archive(self):
        if not (root:=os.getenv("CUPHEAD_PRIVATE_AUDIT")):
            self.skipTest("requires original audit")
        folder=Path(root)
        source=next(p for p in (folder/"CUPHEAD-MANAGED-METHODS.jsonl",folder/"methods.jsonl") if p.is_file())
        game=m.read_methods(source,m.GAME)
        row=game[m.START]
        key,name=m.verify_start_archive(row)
        self.assertTrue(key and name)
        with self.assertRaisesRegex(m.TitleAudioSourceError,"original_start_body"):
            m.verify_start_archive(dict(row,local_signature_hex="0700"))


NATIVE_FIXTURE=r"""
#include "cuphead_title_audio_clone.h"
#include "cuphead_unity_create.h"

static _Alignas(8) unsigned char arena[16384];
static unsigned char *prototype,*cloned_owner;
static CupTitleAwake title;
static CupTitleAudioStart branch;
static CupTitleAudioCloneServices service;
static unsigned loads,clones;
static const uint16_t authored[]={0x41,0x57};
static const uint16_t key_words[]={0x52,0x65};

static int order(const CupSceneComponentRow *rows,uint32_t n,uint32_t *slots,void *p)
{
    (void)rows; (void)n; (void)slots; (void)p;
    return 0;
}
static int make(uint32_t tag,unsigned char **owner,unsigned char **pose,unsigned char **comp)
{
    *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    *pose=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    *comp=cup_rt_new(tag,4);
    unsigned char *name=cup_rt_intern_string(authored,2);
    return *owner && *pose && *comp && name && cup_u_register_named_gameobject(*owner,*pose,name) &&
        cup_u_publish_transform_parent(*pose,0,CUP_NATIVE_TRANSFORM) &&
        cup_u_publish_gameobject_active_self(*owner,1) &&
        cup_u_register(*comp,*owner) && cup_u_publish_monobehaviour_provenance(*comp);
}
static int load(void *p,const unsigned char *key,unsigned char **out)
{
    uint16_t units[2];
    if (p!=&branch || ++loads!=1 || !cup_rt_copy_string_units(key,units,2) ||
        units[0]!=key_words[0] || units[1]!=key_words[1] ||
        cup_aot_title_start_audio(&branch,&title,&service)) return 0;
    *out=prototype;
    return 1;
}
static int clone(void *p,unsigned char *source,CupTitleAudioClone *out)
{
    unsigned char *transform=0,*receiver=0;
    if (p!=&branch || source!=prototype || ++clones!=1) return 0;
    if (@REUSE@) {
        if (!cup_u_read_component_gameobject(source,&cloned_owner)) return 0;
        transform=cup_u_get_transform(cloned_owner,CUP_NATIVE_TRANSFORM);
        receiver=source;
    } else if (!make(0x020009b5u,&cloned_owner,&transform,&receiver)) return 0;
    out->root_transform=transform;
    out->count=2;
    out->rows[0].component=transform; out->rows[0].transform=transform;
    out->rows[1].component=receiver; out->rows[1].transform=transform;
    return 1;
}
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint32_t g=cup_rt_generation();
    unsigned char *go=0,*tr=0,*receiver=0,*prototype_go=0,*prototype_tr=0;
    if (!make(0x020009b2u,&go,&tr,&receiver) ||
        !make(0x020009b5u,&prototype_go,&prototype_tr,&prototype)) return 2;
    const CupSceneMembershipComponent parts[]={{tr,tr,0},{receiver,tr,0}};
    const CupSceneWorldRoot root={tr,parts,2};
    if (!cup_u_scene_membership_publish_world(g,&root,1,order,0)) return 3;
    title.owner=&title;title.epoch=cup_u_scene_membership_world_epoch(g);
    title.generation=g;title.receiver=receiver;
    service.context=&branch;service.load=load;service.instantiate=clone;
    if (cup_aot_title_start_audio(&branch,&title,&service) || loads) return 4;
    title.finished=1;
    const int done=cup_aot_title_start_audio(&branch,&title,&service);
    unsigned char *current=0;
    if (!cup_aot_title_audio_read_current(&current) || loads!=1 || clones!=1 ||
         cup_aot_title_start_audio(&branch,&title,&service)) return 5;
    if (@REUSE@) return !done && !current && !branch.finished ? 0 : 6;
    if (!done || !branch.finished || !current || current==prototype ||
        !cup_u_scene_membership_is_persistent(g,cloned_owner)) return 7;
    const unsigned char *name=0,*original=0;
    uint16_t code=0;
    if (!cup_u_read_named_gameobject(cloned_owner,&name) ||
        !cup_rt_string_char_at(name,0,&code) || code!=0x4e ||
        !cup_u_read_named_gameobject(prototype_go,&original) || original==name ||
        !cup_rt_string_char_at(original,0,&code) || code!=0x41) return 8;
    CupTitleAudioStart existing={0};
    return !cup_aot_title_start_audio(&existing,&title,0) || !existing.finished ||
           loads!=1 || clones!=1 ? 9 : 0;
}
"""


class TitleAudioCloneNativeTests(unittest.TestCase):
    def test_native_title_audio_resource_branch(self):
        audit,cc=os.getenv("CUPHEAD_PRIVATE_AUDIT"),os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("requires authorized original audit and ARM11")
        from tools.cuphead_builder import cuphead_title_audio_awake as aa
        from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11
        root=Path(audit)
        methods=m.read_methods(next(p for p in (root/"CUPHEAD-MANAGED-METHODS.jsonl",root/"methods.jsonl")
                                    if p.is_file()),m.GAME)
        record={"schema":"cuphead-title-audio-resource-v1","assembly_sha256":m.ASSET_LOADER_GAME_SHA,
                "target_type":m.AUDIO,"kinds":{"Transform":1,"MonoBehaviour":1},
                "receiver":1,"key":"Re","original_clone_name":"New","spatial":[{"active":1}],
                "owners":[{"components":[{"slot":0,"kind":"Transform"},{"slot":1,"kind":"MonoBehaviour"}]}]}
        source=aa.emit(methods)+m.emit_resource_branch(record)
        with self.assertRaisesRegex(m.TitleAudioSourceError,"native_lifecycle_inventory"):
            m.emit_resource_branch(dict(record,kinds={"Transform":1,"MonoBehaviour":2}))
        for reuse in (0,1):
            with self.subTest(reuse=bool(reuse)):
                run_private_arm11(source+NATIVE_FIXTURE.replace("@REUSE@",str(reuse)),cc,
                                  extra_sources=("cuphead_scene_membership.c","cuphead_managed_string.c"))
