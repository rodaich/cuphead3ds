from hashlib import sha256
import os
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Obj

from tools.cuphead_builder.cuphead_start_font_sources import (
    FontSourceError,inspect,verify_bank,legacy_sfnt,legacy_catalog,
)


def ptr(file,pid):
    return Obj(m_FileID=file,m_PathID=pid)


def row(file,pid,kind,value):
    return Obj(type=Obj(name=kind),assets_file=file,path_id=pid,read=lambda:value)


def cabset(kind):
    src=Obj(objects={},externals=[])
    script_source=Obj(objects={},externals=[])
    src.externals=[Obj(path="archive:/CAB-main/CAB-script")]
    script_source.objects[11]=row(script_source,11,"MonoScript",
                                   Obj(m_AssemblyName="Assembly-CSharp.dll",m_Namespace="TMPro",
                                       m_ClassName="TMP_FontAsset"))
    src.objects[2]=row(src,2,"Font",Obj())
    src.objects[3]=row(src,3,"Material",Obj())
    src.objects[4]=row(src,4,"MonoBehaviour",Obj(m_Script=ptr(1,11)))
    def entry(name,pid):
        return name,Obj(asset=ptr(0,pid),preloadIndex=0,preloadSize=1)
    bundle=Obj(m_IsStreamedSceneAssetBundle=False,m_PreloadTable=[ptr(0,2)],
               m_Container=[entry("assets/a(FONT).ttf",2)] if kind==1 else
                           [entry("assets/a.mat",3),entry("assets/b.asset",4)])
    src.objects[1]=row(src,1,"AssetBundle",bundle)
    return {"CAB-main":src,"CAB-script":script_source},bundle


def synthetic_sfnt():
    tables=[(b"head",54),(b"cmap",4),(b"maxp",6),(b"glyf",6),(b"loca",4)]
    raw=bytearray(struct.pack(">4sHHHH",b"\0\1\0\0",len(tables),0,0,0))
    offset=12+16*len(tables)
    for name,size in tables:
        raw.extend(struct.pack(">4sIII",name,0,offset,size))
        offset+=(size+3)&~3
    return bytes(raw)+bytes(offset-len(raw))


class FontSourceTests(unittest.TestCase):
    def test_precise_legacy_container_identity_without_global_search(self):
        members,bundle=cabset(1)
        self.assertEqual(inspect(members,1,"A(Font)"),[{"cab":"CAB-main","path":2,"preload":[0,1],"class":"Font"}])
        self.assertEqual(inspect(members,1,"A(Font).ttf")[0]["path"],2)
        bundle.m_Container.append(("OTHER/a(font).ttf",Obj(asset=ptr(0,2),preloadIndex=0,preloadSize=1)))
        with self.assertRaisesRegex(FontSourceError,"font_legacy_name"):
            inspect(members,1,"a(font).ttf")

    def test_typed_legacy_font_selects_unique_concrete_object_under_shared_key(self):
        members,bundle=cabset(1)
        name,font=bundle.m_Container[0]
        material=Obj(asset=ptr(0,3),preloadIndex=0,preloadSize=1)
        bundle.m_Container=[(name,material),(name,font),(name,font)]
        self.assertEqual(inspect(members,1,"a(font)")[0]["path"],2)
        file=members["CAB-main"]
        file.objects[5]=row(file,5,"Font",Obj())
        bundle.m_Container.append((name,Obj(asset=ptr(0,5),preloadIndex=0,preloadSize=1)))
        with self.assertRaisesRegex(FontSourceError,"font_legacy_name"):
            inspect(members,1,"a(font)")

    def test_tmp_materials_and_exact_script_without_asserting_runtime_order(self):
        members,bundle=cabset(2)
        rows=inspect(members,2,"unused")
        self.assertEqual([r["class"] for r in rows],["Material","TMP_FontAsset"])
        self.assertEqual(rows[1]["script"],["CAB-script",11])
        members["CAB-main"].externals=[Obj(path="unrelated/assets")]
        with self.assertRaisesRegex(FontSourceError,"font_external_pointer"):
            inspect(members,2,"unused")
        members["CAB-main"].externals=[Obj(path="archive:/CAB-main/CAB-script")]
        bundle.m_Container[0][1].asset=ptr(0,2)
        with self.assertRaisesRegex(FontSourceError,"font_tmp_script"):
            inspect(members,2,"unused")

    def test_sfnt_validation_and_private_payload_capture(self):
        blob=synthetic_sfnt()
        self.assertEqual(legacy_sfnt(list(blob)),blob)
        broken=bytearray(blob)
        struct.pack_into(">I",broken,12+16+8,12+16*5)
        with self.assertRaisesRegex(FontSourceError,"font_legacy_payload_directory"):
            legacy_sfnt(bytes(broken))
        with self.assertRaisesRegex(FontSourceError,"font_legacy_payload_magic"):
            legacy_sfnt(b"ttcf"+blob[4:])
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            bank=tuple((k,i,f"font_{k}_{i}","a(Font)") for k,n in ((1,20),(2,30)) for i in range(1,n+1))
            for _,_,name,_ in bank:
                (root/name).write_bytes(b"fixture")
            def load(path,stamp,visit):
                members,_=cabset(int(path.name.split("_")[1]))
                obj=members["CAB-main"].objects[2]
                obj.read=lambda:Obj(m_FontData=list(blob) if path.name=="font_1_1" else [])
                return visit(members,None)
            payloads={}
            rows,problems=verify_bank(root,bank,loader=load,legacy_payloads=payloads)
            self.assertEqual(problems,{})
            self.assertEqual(payloads,{1:blob})
            self.assertEqual(rows[0]["legacy_payload"]["file"],"font-01.sfnt")
            self.assertEqual(rows[1]["payload_blocked"],"font_legacy_payload_empty")
            self.assertNotIn("legacy_payload",rows[20])

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_private_legacy_catalog_authenticates_live_arm11_reads(self):
        from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11
        blob=synthetic_sfnt()
        bank=tuple((k,i,f"font_{k}_{i}","a(Font)") for k,n in ((1,20),(2,30)) for i in range(1,n+1))
        rows=[{"kind":k,"ordinal":i,"bundle":name,"legacy_payload":{
            "file":f"font-{i:02d}.sfnt","bytes":len(blob),"sha256":sha256(blob).hexdigest()}}
            for k,i,name,_ in bank]
        source=legacy_catalog(rows,bank).decode("ascii")+r"""
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
static const unsigned char font[]={@FONT@};
static unsigned char scratch[sizeof font];
static _Alignas(8) unsigned char arena[4096];
static CupLegacyFontSource source;
static unsigned visits,damage;
static unsigned char *bundle,*asset;
static uint32_t done;
static int read(void *ctx,uint32_t slot,void *p,uint32_t n)
{
    if (ctx!=&source || slot!=1u || n!=sizeof font || p!=scratch ||
        cup_legacy_font_read(&source,1,bundle,asset,scratch,sizeof scratch,&done))
        return 0;
    ++visits;
    for (uint32_t i=0;i<n;++i) scratch[i]=font[i];
    if (damage) scratch[n-1]^=1u;
    return 1;
}
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        !cup_legacy_font_bind(&source,cup_rt_generation(),cup_original_legacy_fonts,&source,read))
        return 1;
    bundle=cup_rt_intern_string(bundle1,sizeof bundle1/sizeof bundle1[0]);
    asset=cup_rt_intern_string(asset1,sizeof asset1/sizeof asset1[0]);
    if (!bundle || !asset ||
        cup_legacy_font_read(&source,2,bundle,asset,scratch,sizeof scratch,&done) ||
        cup_legacy_font_read(&source,1,asset,bundle,scratch,sizeof scratch,&done) ||
        cup_legacy_font_read(&source,1,bundle,asset,scratch,1,&done) || done || visits)
        return 2;
    damage=1u;
    if (cup_legacy_font_read(&source,1,bundle,asset,scratch,sizeof scratch,&done) || done || visits!=1u)
        return 3;
    damage=0;
    if (!cup_legacy_font_read(&source,1,bundle,asset,scratch,sizeof scratch,&done) ||
        done!=sizeof font || visits!=2u) return 4;
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        cup_legacy_font_read(&source,1,bundle,asset,scratch,sizeof scratch,&done)) return 5;
    return 0;
}
""".replace("@FONT@",",".join(str(v) for v in blob))
        run_private_arm11(source,os.environ["ARM11_CC"],extra_sources=(
            "cuphead_legacy_font_payload.c","cuphead_managed_string.c","cuphead_sha256.c"))

    def test_exact_route_physical_admission_and_private_coverage(self):
        with TemporaryDirectory() as temp:
            root=Path(temp)
            bank=tuple((k,i,f"font_{k}_{i}","a(Font)") for k,n in ((1,20),(2,30)) for i in range(1,n+1))
            for _,_,name,_ in bank[:-1]:
                (root/name).write_bytes(b"fixture")
            def load(path,stamp,visit):
                self.assertEqual(path.parent,root.resolve(strict=True))
                self.assertEqual(stamp[2],7)
                members,_=cabset(int(path.name.split("_")[1]))
                return visit(members,None)
            rows,problems=verify_bank(root,bank,loader=load)
            self.assertEqual(problems,{"font_bundle_missing":1})
            self.assertEqual(sum("objects" in row for row in rows),49)
            self.assertEqual(rows[-1]["blocked"],"font_bundle_missing")


if __name__=="__main__":
    unittest.main()
