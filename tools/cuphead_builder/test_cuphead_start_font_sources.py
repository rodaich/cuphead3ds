import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Obj

from tools.cuphead_builder.cuphead_start_font_sources import (
    FontSourceError,inspect,verify_bank,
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
