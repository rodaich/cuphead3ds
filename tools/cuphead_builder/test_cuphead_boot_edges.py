import unittest
try:
    from .cuphead_boot_edges import trace
except ImportError:
    from cuphead_boot_edges import trace


def call(op, table, rid, symbol):
    return {"opcode": op, "operand": {"kind": "metadata_token", "table": table, "rid": rid, "symbol": symbol}}


class BootEdgesTests(unittest.TestCase):
    def test_virtual_and_external_edges_are_not_mistaken_for_direct_edges(self):
        one = 0x06000001
        rows = {
            one: {"body_status": "decoded", "instructions": [
                call("callvirt", "MethodDef", 2, "Fixture::Concrete"),
                call("callvirt", "MethodDef", 3, "Fixture::Virtual"),
                call("newobj", "MemberRef", 12, "UnityEngine.GameObject::.ctor"),
                call("call", "MethodDef", 4, "Fixture::NoBody"),
            ]},
            one + 1: {"body_status": "decoded", "is_virtual": False, "is_static": False,
                      "instructions": [call("call", "MethodDef", 1, "Fixture::Root")]},
            one + 2: {"body_status": "decoded", "is_virtual": True, "is_static": False, "instructions": []},
        }
        report = trace(rows, [one])
        self.assertEqual(report["visited_methods"], 3)
        self.assertEqual(len(report["direct_edges"]), 3)
        self.assertEqual({x["kind"] for x in report["boundaries"]},
                         {"virtual dispatch", "external or symbolic newobj", "no decoded body"})


if __name__ == "__main__":
    unittest.main()
