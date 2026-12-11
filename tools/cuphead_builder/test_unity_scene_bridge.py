import unittest
from types import SimpleNamespace as NS
from unity_scene_bridge import collect_hierarchy, compile_hierarchy, SceneBridgeError, synthetic_fixture
from synthetic_scene_runtime import scene_bytes, FIXTURE_ROWS

def ptr(path, file=0):
    return dict(m_PathID=path,m_FileID=file)

class Reader:
    owner=object()
    def __init__(self,kind,path,fields,owner=None):
        self.type=NS(name=kind)
        self.path_id=path
        self.assets_file=self.owner if owner is None else owner
        self.fields=fields
    def read_typetree(self):
        return self.fields

def go(path,active):
    return Reader("GameObject",path,dict(m_IsActive=active))

def tr(path,owner,father,kind="Transform"):
    return Reader(kind,path,dict(m_GameObject=ptr(owner),m_Father=ptr(father)))

class BridgeTests(unittest.TestCase):
    def test_original_synthetic_fixture(self):
        data,ids=synthetic_fixture()
        self.assertEqual(data,scene_bytes(FIXTURE_ROWS))
        self.assertEqual(list(ids.values()),[1,2,3,4])

    def test_reader_api(self):
        a,b,c,d=(1<<45)+1,(1<<45)+2,(1<<45)+3,(1<<45)+4
        readers=[tr(95,d,93),go(c,False),tr(92,b,91,"RectTransform"),
                 go(a,True),tr(91,a,0),go(b,True),tr(93,c,91),go(d,True)]
        nodes=collect_hierarchy(readers)
        data,ids=compile_hierarchy(nodes,{a:(1,10),b:(2,20),c:(1,30),d:(2,40)})
        self.assertEqual(data,scene_bytes(FIXTURE_ROWS))
        self.assertEqual(ids[str(d)],4)

    def test_invalid_readers(self):
        ext=tr(9,1,0)
        ext.fields["m_Father"]=ptr(1,1)
        cases=[[go(1,True),ext], [go(1,True),tr(9,1,99)],
               [go(1,True),tr(9,2,0)], [go(1,True)],
               [go(1,True),go(1,True)], [go(1,True),tr(9,1,0),tr(8,1,0)],
               [go(1,2)], [go(1,True),Reader("Transform",9,{},object())]]
        for i,readers in enumerate(cases):
            with self.subTest(i=i),self.assertRaises(SceneBridgeError):
                collect_hierarchy(readers)

    def test_cycle_and_binding_validation(self):
        for nodes,bindings in [({1:(2,1),2:(1,1)},{1:(1,0),2:(1,0)}),
                               ({1:(None,1)},{}),({1:(None,1)},{1:(0,0)}),
                               ({1:(99,1)},{1:(1,0)}),({1:(None,1)},{1:(1,-1)})]:
            with self.subTest(nodes=nodes,bindings=bindings),self.assertRaises(SceneBridgeError):
                compile_hierarchy(nodes,bindings)

    def test_parent_first_even_if_id_is_larger(self):
        data,ids=compile_hierarchy({1:(9,1),9:(None,1)},{1:(2,20),9:(1,10)})
        self.assertEqual(ids,{"9":1,"1":2})
        self.assertEqual(data,scene_bytes([(1,1,0xffffffff,1,10),(2,2,0,1,20)]))
