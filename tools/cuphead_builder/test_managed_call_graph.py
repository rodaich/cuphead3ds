from types import SimpleNamespace as NS
import unittest
from managed_call_graph import analyze_closure

def body(*calls):
    return NS(instructions=[NS(opcode="call",operand=NS(table=table,rid=rid)) for table,rid in calls])
def member(ns,typ,method):
    return NS(Class=NS(row=NS(TypeNamespace=ns,TypeName=typ)),Name=method)

class GraphTests(unittest.TestCase):
    def test_closure(self):
        bodies={1:body((6,2),(10,1)),2:body((6,1),(10,2),(43,1))}
        external={1:member("UnityEngine","Application","Quit"),
                  2:member("Other","Private","Call")}
        r=analyze_closure([1],bodies.get,external.get)
        self.assertEqual(r["methods_visited"],2)
        self.assertEqual(r["public_api_calls"],{"UnityEngine.Application::Quit":1})
        self.assertEqual(r["call_counts"]["other_memberref_calls"],1)
        self.assertFalse(r["limit_reached"])
    def test_bound(self):
        r=analyze_closure([1],lambda x:body((6,x+1)),lambda _:None,limit=3)
        self.assertEqual(r["methods_visited"],3)
        self.assertTrue(r["limit_reached"])
