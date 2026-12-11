import unittest
from types import SimpleNamespace as NS
from callback_dependency_audit import summarize_body

def body(ops,eh=()):
    return NS(instructions=[NS(opcode=op,operand=NS(table=t)) for op,t in ops],exception_handlers=eh)

class DependencyTests(unittest.TestCase):
    def test_noop(self):
        self.assertTrue(summarize_body(body([("nop",None),("ret",None)]))["isolated_execution_eligible"])
    def test_calls_and_state(self):
        result=summarize_body(body([("ldarg.0",None),("ldfld",4),("call",6),("callvirt",10),("ldstr",None),("ret",None)]))
        self.assertEqual(result["calls"],2)
        self.assertEqual(result["methoddef_calls"],1)
        self.assertEqual(result["memberref_calls"],1)
        self.assertEqual(result["field_accesses"],1)
        self.assertFalse(result["isolated_execution_eligible"])
    def test_exception_or_empty(self):
        self.assertFalse(summarize_body(body([("ret",None)],["handler"]))["isolated_execution_eligible"])
        self.assertFalse(summarize_body(body([]))["isolated_execution_eligible"])
