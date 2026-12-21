import os
import struct
import shlex
import shutil
import subprocess
import unittest
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import Mock,patch

from tools.cuphead_builder import cuphead_title_preload_sources as source
from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11


class TitlePreloadSourceTests(unittest.TestCase):
    def test_music_clip_metadata_keeps_game_audio_core_and_serialized_ids_separate(self):
        from tools.cuphead_builder import cuphead_title_audio_clip_type as clip
        from tools.cuphead_builder.cuphead_collision_layout import Metadata

        def ix(table,row):
            return SimpleNamespace(table=SimpleNamespace(name=table),row=row)

        def typ(name,scope=None):
            ns,_,leaf=name.rpartition(".")
            return SimpleNamespace(TypeNamespace=ns,TypeName=leaf,ResolutionScope=scope,
                 Flags=SimpleNamespace(tdInterface=False,tdAbstract=False))

        def assembly(name,rev=1):
            return SimpleNamespace(Name=name,MajorVersion=1,MinorVersion=0,BuildNumber=0,
                RevisionNumber=rev,Culture="",PublicKey=b"",Flags=SimpleNamespace(afPublicKey=False))

        def tables(**kwargs):
            return SimpleNamespace(**{key:SimpleNamespace(rows=val) for key,val in kwargs.items()})

        def image(t):
            return SimpleNamespace(net=SimpleNamespace(mdtables=t))

        audio_ref=assembly(clip.AUDIO_MODULE)
        core_ref=assembly(clip.CORE_MODULE)
        callback=typ("System.Action`1",ix("AssemblyRef",assembly("System.Core")))
        game_clip=typ(clip.AUDIO_TYPE,ix("AssemblyRef",audio_ref))
        base=typ("UnityEngine.Object",ix("AssemblyRef",core_ref))
        real_clip=typ(clip.AUDIO_TYPE)
        real_clip.Extends=ix("TypeRef",base)
        pcm_reader,pcm_seek=typ("PCMReaderCallback"),typ("PCMSetPositionCallback")
        real_clip.FieldList=[SimpleNamespace(row=SimpleNamespace(Name=name,Signature=sig,
            Flags=SimpleNamespace(fdStatic=False,fdPrivate=True)))
            for name,sig in (("m_PCMReaderCallback",b"\x06\x12\x2c"),
                             ("m_PCMSetPositionCallback",b"\x06\x12\x30"))]
        refs=[typ("Unused") for _ in range(0x48)]
        refs[0x17-1]=callback
        refs[0x48-1]=game_clip
        audio=tables(Assembly=[assembly(clip.AUDIO_MODULE)],AssemblyRef=[core_ref],TypeRef=[base],
                     TypeDef=[typ("Unused"),real_clip]+[typ("Unused") for _ in range(8)]+[pcm_reader,pcm_seek],
                     NestedClass=[SimpleNamespace(NestedClass=SimpleNamespace(row=row),
                        EnclosingClass=SimpleNamespace(row=real_clip)) for row in (pcm_reader,pcm_seek)])
        core=tables(Assembly=[assembly(clip.CORE_MODULE)],
                    TypeDef=[typ("Unused"),typ("Other"),typ("UnityEngine.Object")])
        md=Metadata.__new__(Metadata)
        md.directory=Path(".")
        md.game=image(tables(TypeRef=refs,AssemblyRef=[audio_ref,callback.ResolutionScope.row]))
        md.load=lambda p: image({clip.AUDIO_MODULE:audio,clip.CORE_MODULE:core}[p.stem])
        hashes={clip.AUDIO_MODULE:"b"*64,clip.CORE_MODULE:"c"*64}
        with patch.object(clip,"linked_clr_type",return_value=callback) as resolve:
            receipt=clip.prove(md,"a"*64,hashes)
            resolve.assert_called_once_with(md,callback,"System.Core")
            self.assertEqual(tuple(receipt[k] for k in ("method","game_element_ref",
                "clip_definition","audio_base_ref","object_definition","serialized_class")),
                (0x06000b5d,0x01000048,0x02000002,0x01000001,0x02000003,83))
            self.assertEqual(receipt["audio_module_sha256"],"b"*64)
            self.assertNotIn("native_tag",receipt)
            for obj,attr,val in ((game_clip,"ResolutionScope",ix("AssemblyRef",core_ref)),
              (audio.Assembly.rows[0],"RevisionNumber",2),
              (audio.TypeDef,"rows",[real_clip,typ(clip.AUDIO_TYPE)]),
              (real_clip,"Extends",ix("TypeDef",core.TypeDef.rows[-1])),
              (base,"TypeName","Component")):
                with self.subTest(attr=attr), patch.object(obj,attr,val), self.assertRaises(ValueError):
                    clip.prove(md,"a"*64,hashes)

    def test_music_clip_metadata_refuses_module_symlink(self):
        from tools.cuphead_builder import cuphead_title_audio_clip_type as clip
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            audio=root/(clip.AUDIO_MODULE+".dll")
            core=root/(clip.CORE_MODULE+".dll")
            audio.write_bytes(b"audio")
            core.write_bytes(b"core")
            self.assertNotEqual(*clip.stable_images(root).values())
            audio.unlink()
            try:
                audio.symlink_to(core)
            except (OSError,NotImplementedError):
                self.skipTest("symlink unavailable")
            with self.assertRaises(ValueError):
                clip.stable_images(root)

    def test_serialized_keys_use_ordinal_comparison_and_names_keep_duplicates(self):
        rows=[{"sceneName":"Scene_title","assetNames":["unrelated"]},
              {"sceneName":"scene_title","assetNames":["entry","A","entry",""]}]
        self.assertEqual(source.title_names("scene_title",rows),
                         tuple(source.units(x) for x in ("entry","A","entry","")))
        self.assertIsNone(source.title_names("unrelated",rows))
        with self.assertRaises(ValueError):
            source.title_names("scene_title",rows+[{"sceneName":"Scene_title","assetNames":[]}])
        with self.assertRaises(ValueError):
            source.title_names("scene_title",[{"sceneName":"scene_title","assetNames":None}])

    def test_original_catalog_rejects_nonunique_loader_site_without_guessing(self):
        resources=SimpleNamespace(manager_paths=(),manager_trees=lambda:())
        lookup=(("fixture",4),{"m_FileID":0,"m_PathID":5})
        node={"kind":"MonoBehaviour","scope":("fixture",6),"script":(source.GAME,"","SpriteAtlasLoader")}
        for nodes in ([],[node,node]):
            with self.subTest(matches=len(nodes)), patch.object(source,"Resources",return_value=resources), \
                    patch.object(source,"lookup_boot_resource",return_value=lookup), \
                    patch.object(source,"resource_prefab",return_value=(None,[{"components":nodes}],None)), \
                    patch.object(source,"parsed_script") as load:
                with self.assertRaisesRegex(source.SourceError,"^atlas_singleton_site$"):
                    source.source_inputs(Path("."),"fixture","title",None)
                load.assert_not_called()

    def test_loader_schema_requires_same_original_header_and_reports_fixed_phase(self):
        component=("fixture",1)
        script=("fixture",2)
        loc=Path("fixture")
        header={"m_Script":{"m_FileID":0,"m_PathID":2},"m_Enabled":1}
        data={"sceneAssetDatabase":{"m_FileID":0,"m_PathID":4}}
        object_reader=Mock()
        object_reader.read_typetree.return_value=header
        graph=SimpleNamespace(cache={loc:{}},external_lists={loc:[]},readers={loc:{}})
        resources=SimpleNamespace(resolver=graph,reader=lambda n:(loc,object_reader),
                                  follow=lambda node,pointer,kind:script,
                                  read=lambda n:{"m_AssemblyName":source.GAME,"m_Namespace":"",
                                                 "m_ClassName":"SpriteAtlasLoader"})
        with patch.object(source,"file_sha",return_value="fixture"),patch.object(source,"script_header",return_value=header), \
                patch.object(source,"generate_script_payload",return_value=({**header,**data},tuple(data))) as generated:
            parsed,digest=source.parsed_script(resources,component,object(),"SpriteAtlasLoader",
                                                tuple(data),"atlas_loader")
            self.assertEqual(parsed["sceneAssetDatabase"],data["sceneAssetDatabase"])
            self.assertEqual(digest,{"fixture":"fixture"})
            generated.return_value=({**header,**data,"m_Enabled":0},tuple(data))
            with self.assertRaisesRegex(source.SourceError,"^atlas_loader_payload$"):
                source.parsed_script(resources,component,object(),"SpriteAtlasLoader",tuple(data),"atlas_loader")

    def test_database_stock_wire_consumes_all_arrays_from_authenticated_header(self):
        def node(kind,name,*children,align=0):
            return SimpleNamespace(m_Type=kind,m_Name=name,m_Children=children,m_MetaFlag=align)
        def pointer_node(name):
            return node("PPtr",name,node("SInt32","m_FileID"),node("SInt64","m_PathID"))
        stock=node("MonoBehaviour","Base",pointer_node("m_GameObject"),node("UInt8","m_Enabled",align=0x4000),
                   pointer_node("m_Script"),node("string","m_Name"))
        version=(2017,4,9)
        def pointer(file,id_):
            return struct.pack("<iq",file,id_)
        def text(value):
            raw=value.encode("utf-8")
            return struct.pack("<i",len(raw))+raw+b"\0"*((-len(raw))%4)
        def names(*values):
            return struct.pack("<i",len(values))+b"".join(map(text,values))
        prefix=pointer(0,0)+b"\x01\0\0\0"+pointer(1,19)+text("db")
        body=names("persistent")+names()+struct.pack("<i",2)
        body+=text("scene_title")+names("á","b","á")+text("Scene_title")+names()
        raw=prefix+body
        head={"m_GameObject":{"m_FileID":0,"m_PathID":0},"m_Script":{"m_FileID":1,"m_PathID":19},"m_Enabled":1}
        mock=SimpleNamespace(assets_file=SimpleNamespace(unity_version="2017.4.9f1"),
                             version=version,type=SimpleNamespace(name="MonoBehaviour"),
                             byte_start=4,byte_size=len(raw),reader=SimpleNamespace(endian="<"),
                             get_raw_data=lambda:raw)
        def decode(header=head,wire=source.DB_WIRE):
            with patch.object(source,"mono_stock",return_value=stock):
                return source.decode_original_db(mock,header,wire,"atlas_database")
        decoded=decode()
        self.assertEqual(source.title_names("scene_title",decoded["INTERNAL_sceneAssetMappings"]),
                         tuple(map(source.units,("á","b","á"))))
        self.assertEqual(source.title_names("Scene_title",decoded["INTERNAL_sceneAssetMappings"]),())
        with self.assertRaisesRegex(source.SourceError,"^atlas_database_local_header$"):
            decode(wire=None)
        with self.assertRaisesRegex(source.SourceError,"^atlas_database_local_extent$"):
            decode({**head,"m_Enabled":0})
        for wrong in (raw+b"\0\0\0\0",raw[:-1],prefix+struct.pack("<i",-1)+body):
            with self.subTest(length=len(wrong)):
                mock.get_raw_data=lambda:wrong
                mock.byte_size=len(wrong)
                with self.assertRaisesRegex(source.SourceError,"^atlas_database_local_extent$"):
                    decode()

    def test_location_database_binds_exact_private_serialize_field_and_complete_wire(self):
        def index(kind,row):
            return SimpleNamespace(table=SimpleNamespace(name=kind),row=row)
        options=SimpleNamespace(fdPrivate=True,fdStatic=False,fdInitOnly=False,
                                fdNotSerialized=False,fdLiteral=False)
        fields={rid:SimpleNamespace(Name=name,Signature=bytes.fromhex(sig),Flags=options)
                for rid,name,sig in source.LOCATION_FIELDS}
        def named(name,ns="UnityEngine",**kw):
            return SimpleNamespace(TypeName=name,TypeNamespace=ns,**kw)
        base=named("ScriptableObject")
        ctor=SimpleNamespace(Name=".ctor",Signature=bytes.fromhex("200001"),
                             Flags=SimpleNamespace(mdStatic=False))
        annotation=named("SerializeField",MethodList=[index("MethodDef",ctor)])
        owner=named("AssetLocationDatabase","",Extends=index("TypeRef",base),
                    Flags=SimpleNamespace(tdAutoLayout=True,tdInterface=False,tdAbstract=False),
                    FieldList=[index("Field",f) for f in fields.values()])
        ctor_ref=SimpleNamespace(Name=ctor.Name,Signature=ctor.Signature,Class=index("TypeRef",annotation))
        attr=SimpleNamespace(Parent=index("Field",fields[0x1520]),Type=index("MemberRef",ctor_ref),
                             Value=bytes.fromhex("01000000"))
        table=SimpleNamespace(CustomAttribute=SimpleNamespace(rows=[attr]))
        meta=SimpleNamespace(game=SimpleNamespace(net=SimpleNamespace(mdtables=table)),
                             resolve_ref=Mock(side_effect=lambda t,r:(t,r,"UnityEngine.CoreModule")))
        lookup=lambda t,k,r:owner if k=="TypeDef" and r==0x3a9 else fields[r]
        with patch.object(source,"at",side_effect=lookup):
            self.assertIs(source.prove_location_wire(meta),source.LOCATION_WIRE)
            attr.Parent=index("Field",fields[0x1521])
            with self.assertRaises(ValueError):
                source.prove_location_wire(meta)
            attr.Parent=index("Field",fields[0x1520])
            meta.resolve_ref.side_effect=lambda t,r:(t,r,"same-name-decoy")
            with self.assertRaises(ValueError):
                source.prove_location_wire(meta)

        def node(kind,name,*children,align=0):
            return SimpleNamespace(m_Type=kind,m_Name=name,m_Children=children,m_MetaFlag=align)
        def pointer_node(name):
            return node("PPtr",name,node("SInt32","m_FileID"),node("SInt64","m_PathID"))
        stock=node("MonoBehaviour","Base",pointer_node("m_GameObject"),node("UInt8","m_Enabled",align=0x4000),
                   pointer_node("m_Script"),node("string","m_Name"))
        head={"m_GameObject":{"m_FileID":0,"m_PathID":0},"m_Script":{"m_FileID":1,"m_PathID":19},"m_Enabled":1}
        raw=struct.pack("<iqB3xiqi",0,0,1,1,19,0)+struct.pack("<ii",1,3)+b"BaZ\0"
        obj=SimpleNamespace(assets_file=SimpleNamespace(unity_version="2017.4.9f1"),
                            version=(2017,4,9),type=SimpleNamespace(name="MonoBehaviour"),
                            byte_start=0,byte_size=len(raw),reader=SimpleNamespace(endian="<"),
                            get_raw_data=lambda:raw)
        with patch.object(source,"mono_stock",return_value=stock):
            decoded=source.decode_original_db(obj,head,source.LOCATION_WIRE,"atlas_location")
            self.assertEqual(decoded["dlcAssetNames"],["BaZ"])
            self.assertNotIn("_dlcAssets",decoded)
            for bad in (raw[:-1],raw+b"\0"*4):
                obj.byte_size=len(bad)
                obj.get_raw_data=lambda:bad
                with self.assertRaisesRegex(source.SourceError,"^atlas_location_local_extent$"):
                    source.decode_original_db(obj,head,source.LOCATION_WIRE,"atlas_location")

    @staticmethod
    def title_request_fixture():
        return source.emit("fixture_title",((0x020003b2,tuple(map(source.units,("A","B","A")))),
                                              (0x020003af,None))).decode("ascii")+r"""
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"
#include "cuphead_title_bundle_request.h"
static _Alignas(8) unsigned char arena[8192];
static CupTitlePreloadNames state;
static uint32_t word(const unsigned char *p) {
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint16_t wrong[]={0x46u};
    unsigned char *key=cup_rt_intern_string(cup_original_title_preload_catalog.scene.units,
                                             cup_original_title_preload_catalog.scene.length);
    unsigned char *bad=cup_rt_intern_string(wrong,1u), *a=0,*b=0,*miss1=0,*miss2=0;
    uint32_t count=99u;
    if (!key || !bad || cup_title_preload_names_lookup(&state,0x020003b2,key,&a) ||
        !cup_title_preload_names_open(&state,&cup_original_title_preload_catalog) ||
        cup_title_preload_names_open(&state,&cup_original_title_preload_catalog) ||
        cup_title_preload_names_lookup(&state,0x020003b2,bad,&a) || a ||
        cup_title_preload_names_lookup(&state,0x020003b3,key,&a) || a) return 2;
    if (!cup_title_preload_names_lookup(&state,0x020003b2,key,&a) ||
        !cup_title_preload_names_lookup(&state,0x020003b2,key,&b) || a!=b ||
        !cup_rt_read_mapped_array_count(a,CUP_START_PRELOAD_NAMES,4u,0u,&count) || count!=3u) return 3;
    const unsigned char *strings[3];
    for (uint32_t i=0;i<3u;++i) {
        const unsigned char *slot=cup_rt_array_reference_slot(a,CUP_START_PRELOAD_NAMES,i);
        uint16_t unit=0;
        if (!slot) return 4;
        strings[i]=(const unsigned char *)(uintptr_t)word(slot);
        if (!cup_rt_string_char_at(strings[i],0,&unit) || unit!=(i==1u?'B':'A')) return 4;
    }
    if (strings[0]==strings[2] ||
        !cup_title_preload_names_lookup(&state,0x020003af,key,&miss1) ||
        !cup_title_preload_names_lookup(&state,0x020003af,key,&miss2) || miss1==miss2 ||
        !cup_rt_read_mapped_array_count(miss1,CUP_START_PRELOAD_NAMES,4u,0u,&count) || count) return 5;
    static const uint16_t ca[]={'A'},cb[]={'B'};
    static CupTitleBundleRow rows[]={{.key=ca,.key_units=1,.location=1},{.key=cb,.key_units=1},
                              {.key=ca,.key_units=1,.location=1}};
    static const CupTitleBundleCatalog catalog={{{rows,0x020003b2,3},{0,0x020003af,0}}};
    unsigned char *option=cup_rt_new(CUP_START_ASSET_OPTION,8u);
    const unsigned char *decoy=cup_rt_new_serialized_string(ca,1);
    CupTitleBundleRequest request={0};
    if (!decoy || !option ||
        cup_title_bundle_resolve_request(&state,&catalog,0x020003b2,decoy,option,&request) ||
        request.row ||
        !cup_title_bundle_resolve_request(&state,&catalog,0x020003b2,strings[0],option,&request) ||
        request.row!=&rows[0] || request.ordinal!=0u || request.generation!=cup_rt_generation() ||
        !cup_title_bundle_resolve_request(&state,&catalog,0x020003b2,strings[2],option,&request) ||
        request.row!=&rows[2] || request.ordinal!=2u || request.row->location!=1u) return 6;
    option[4]=1;
    if (cup_title_bundle_resolve_request(&state,&catalog,0x020003b2,strings[2],option,&request)) return 7;
    option[4]=0;
    rows[2].key=cb;
    if (cup_title_bundle_resolve_request(&state,&catalog,0x020003b2,strings[2],option,&request)) return 8;
    rows[2].key=ca;
    unsigned char *at=cup_rt_array_reference_slot(a,CUP_START_PRELOAD_NAMES,2u);
    if (!cup_rt_store_ref(at,(unsigned char *)decoy,CUP_MANAGED_STRING_TAG) ||
        cup_title_bundle_resolve_request(&state,&catalog,0x020003b2,decoy,option,&request) ||
        cup_title_bundle_resolve_request(&state,&catalog,0x020003b2,strings[2],option,&request) ||
        request.row!=&rows[2] || request.ordinal!=2u) return 9;
    if (!cup_rt_bind_arena(arena,sizeof arena) || cup_title_preload_names_lookup(&state,0x020003b2,key,&a) ||
        cup_title_bundle_resolve_request(&state,&catalog,0x020003b2,strings[0],option,&request)) return 10;
    return 0;
}
"""
    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_original_preload_shape_preserves_present_array_and_fresh_empty_miss(self):
        platform=Path(__file__).resolve().with_name("platform")
        run_private_arm11(self.title_request_fixture(),[*shlex.split(os.environ["ARM11_CC"]), "-I",str(platform)],
            extra_sources=("cuphead_title_preload_names.c","cuphead_managed_string.c",
                           platform/"cuphead_title_bundle_request.c"))

    @unittest.skipUnless(os.name!="nt" and shutil.which("cc"),"requires host C compiler")
    def test_native_title_request_proves_exact_preload_ordinal(self):
        base=Path(__file__).resolve().parent
        native,platform=base/"native",base/"platform"
        with tempfile.TemporaryDirectory() as work:
            fixture=Path(work)/"request.c"
            fixture.write_text(self.title_request_fixture(),encoding="ascii")
            exe=Path(work)/"request"
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-no-pie","-fsanitize=undefined",
                "-fno-sanitize-recover=undefined","-I",str(native),"-I",str(platform),str(fixture),
                *(str(native/name) for name in ("cuphead_title_preload_names.c","cuphead_managed_string.c",
                                               "cuphead_object_arena.c")),
                str(platform/"cuphead_title_bundle_request.c"),"-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)


class TitleBundleTests(unittest.TestCase):
    def test_clr_links_do_not_use_unity_only_resolver_and_require_signed_assembly(self):
        from tools.cuphead_builder import cuphead_title_bundle_routes as routes
        def assembly(version=4):
            return SimpleNamespace(Name="mscorlib",MajorVersion=version,MinorVersion=0,BuildNumber=0,
                                   RevisionNumber=0,Culture="",Flags=SimpleNamespace(afPublicKey=False),
                                   PublicKey=bytes.fromhex("b77a5c561934e089"))
        target=SimpleNamespace(TypeNamespace="System.IO",TypeName="Path")
        ref=SimpleNamespace(TypeNamespace=target.TypeNamespace,TypeName=target.TypeName,
                            ResolutionScope=SimpleNamespace(table=SimpleNamespace(name="AssemblyRef"),row=assembly()))
        types=SimpleNamespace(Assembly=SimpleNamespace(rows=[assembly()]),
                              TypeDef=SimpleNamespace(rows=[target]))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"mscorlib.dll").touch()
            meta=SimpleNamespace(directory=root,load=Mock(return_value=SimpleNamespace(net=SimpleNamespace(mdtables=types))),
                                 resolve_ref=Mock(side_effect=AssertionError("Unity-only resolver used for CLR")))
            self.assertIs(routes.linked_clr_type(meta,ref,"mscorlib"),target)
            meta.resolve_ref.assert_not_called()
            types.Assembly.rows=[assembly(3)]
            with self.assertRaises(ValueError):
                routes.linked_clr_type(meta,ref,"mscorlib")

    def test_exact_ascii_bundle_name_and_reject_path_components(self):
        from tools.cuphead_builder import cuphead_title_bundle_routes as routes
        self.assertEqual(routes.stem("bank_","Title_I"),"bank_title_i")
        for name in ("../Title","nested/title","title.wav","á",""):
            with self.assertRaises(ValueError):
                routes.stem("bank_",name)

    def test_same_key_is_typed_and_assetbundle_preload_span_is_checked(self):
        from tools.cuphead_builder import cuphead_title_bundle_routes as routes
        file=SimpleNamespace(objects={})
        def entry(kind,pid):
            return SimpleNamespace(type=SimpleNamespace(name=kind),path_id=pid,assets_file=file)
        payload=SimpleNamespace(m_PreloadTable=[object()],m_Container=[
            ("assets/test/title.png",SimpleNamespace(asset=SimpleNamespace(m_FileID=0,m_PathID=2),
                                                     preloadIndex=0,preloadSize=1)),
            ("assets/test/title.spriteatlas",SimpleNamespace(asset=SimpleNamespace(m_FileID=0,m_PathID=3),
                                                             preloadIndex=0,preloadSize=1))])
        container=entry("AssetBundle",1)
        container.read=lambda:payload
        file.objects.update({1:container,2:entry("Texture2D",2),3:entry("SpriteAtlas",3)})
        self.assertEqual(routes.object_for({"CAB-mock":file},"Title","SpriteAtlas"),("CAB-mock",3))
        with self.assertRaises(ValueError):
            routes.object_for({"CAB-mock":file},"Title","AudioClip")
        payload.m_Container[1][1].preloadSize=2
        with self.assertRaises(ValueError):
            routes.object_for({"CAB-mock":file},"Title","SpriteAtlas")

    def test_missing_file_dlc_and_container_refusal_have_separate_safe_codes(self):
        from tools.cuphead_builder import cuphead_title_bundle_routes as routes
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            catalog=((1,(source.units("Fixture"),)),(2,None))
            out=root/"receipt.json"
            read=Mock()
            for dlc,phase in (({"Fixture"},"bundle_dlc_route"),(set(),"bundle_file")):
                with self.assertRaisesRegex(source.SourceError,"^"+phase+"$"):
                    with source.source_phase("bundle_objects"):
                        routes.prepare(root,("atlas_","music_"),catalog,(dlc,set()),out,loader=read)
                self.assertFalse(out.exists())
            read.assert_not_called()

            (root/"atlas_fixture").write_bytes(b"fixture")
            def loader(path,stamp,select):
                with routes.route_phase("bundle_pointer"):
                    raise ValueError("private object name not for logs")
            with self.assertRaisesRegex(source.SourceError,"^bundle_pointer$"):
                with source.source_phase("bundle_objects"):
                    routes.prepare(root,("atlas_","music_"),catalog,(set(),set()),out,loader=loader)
            self.assertFalse(out.exists())

    def test_proven_shared_directory_preserves_both_original_locations(self):
        import json
        from tools.cuphead_builder import cuphead_title_bundle_routes as routes
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            (root/"atlas_fixture").write_bytes(b"original mock archive A")
            (root/"music_fixture").write_bytes(b"original mock archive B")
            output=root/"receipt.json"
            catalog=((1,(source.units("Fixture"),)),(2,(source.units("Fixture"),)))
            loader=Mock(side_effect=[("CAB-mock-A",3),("CAB-mock-B",4)])
            for absent in (None,True):
                with self.assertRaisesRegex(ValueError,"^bundle_dlc_route$"):
                    routes.prepare(root,("atlas_","music_"),catalog,({"Fixture"},set()),output,
                                   dlc_source=absent,loader=loader)
                self.assertFalse(output.exists())
            loader.assert_not_called()
            self.assertEqual(routes.prepare(root,("atlas_","music_"),catalog,({"Fixture"},set()),output,
                                            dlc_source=routes.DLC_STREAMING_ASSETS,loader=loader),(1,1))
            doc=json.loads(output.read_text())
            self.assertEqual(doc["schema"],"cuphead-original-title-bundles-v3")
            for bank in doc["banks"]:
                for row in bank["rows"]:
                    self.assertEqual(row["bytes"],(root/row["bundle"]).stat().st_size)
            self.assertEqual([(r["bundle"],r["location"],r["kind"]) for bank in doc["banks"] for r in bank["rows"]],
                             [("atlas_fixture",1,"SpriteAtlas"),("music_fixture",0,"AudioClip")])
            self.assertEqual([args[0].name for args,_ in loader.call_args_list],["atlas_fixture","music_fixture"])
