import unittest
from types import SimpleNamespace as NS
from unity_reference_index import ReferenceError, resolve_pointer, select_archive_member

def file_with(*items, externals=()):
    f=NS(objects={},externals=[NS(path=p) for p in externals])
    for pid,kind in items:
        f.objects[pid]=NS(assets_file=f,path_id=pid,type=NS(name=kind))
    return f

class UnityReferenceTests(unittest.TestCase):
    def test_same_path_id_different_files(self):
        a=file_with((42,"GameObject"),externals=("sharedassets0.assets",))
        b=file_with((42,"MonoScript"))
        identity,obj=resolve_pointer(a,{"m_FileID":1,"m_PathID":42},lambda _:b,"MonoScript")
        self.assertIs(obj,b.objects[42])
        self.assertEqual(identity.object_type,"MonoScript")
        _,obj=resolve_pointer(a,{"m_FileID":0,"m_PathID":42},lambda _:self.fail(),"GameObject")
        self.assertIs(obj,a.objects[42])

    def test_invalid_pointer(self):
        a=file_with((42,"GameObject"),externals=("ref.assets",))
        b=file_with((42,"MonoScript"))
        for p,kind in [({"m_FileID":-1,"m_PathID":42},None),
                       ({"m_FileID":2,"m_PathID":42},None),
                       ({"m_FileID":1,"m_PathID":0},None),
                       ({"m_FileID":1,"m_PathID":99},None),
                       ({"m_FileID":1,"m_PathID":42},"GameObject"),
                       ({"m_FileID":True,"m_PathID":42},None)]:
            with self.subTest(p=p),self.assertRaises(ReferenceError):
                resolve_pointer(a,p,lambda _:b,kind)

    def test_path_selection(self):
        paths=["install/data/sharedassets0.assets","other/sharedassets0.assets"]
        self.assertEqual(select_archive_member("archive:/data/sharedassets0.assets",paths),paths[0])
        self.assertEqual(select_archive_member("sharedassets0.assets",paths,"install/data/level0"),paths[0])
        self.assertEqual(select_archive_member("sharedassets0.assets",[paths[1]]),paths[1])
        for ref,ps,source in [("sharedassets0.assets",paths,None),("../sharedassets0.assets",paths,None),
                              ("absent.assets",paths,None),("data/sharedassets0.assets",paths+["duplicate/data/sharedassets0.assets"],None)]:
            with self.subTest(ref=ref),self.assertRaises(ReferenceError):
                select_archive_member(ref,ps,source)
