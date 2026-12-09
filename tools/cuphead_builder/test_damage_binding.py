import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

try:
    from . import cuphead_damage_binding as b
except ImportError:
    import cuphead_damage_binding as b

CLI = Path(b.__file__).resolve()
OWNER, DELEGATE, DAMAGE, MOTOR = ("0x02000003", "0x02000004", "0x02000005", "0x02000006")
FIELD = "0x04000002"


def fixture():
    def cls(name, token, **props):
        return {"assembly": b.ASSEMBLY, "full_name": name, "metadata_token": token, **props}

    def method(owner, name, rid, sig, **props):
        return {"assembly": b.ASSEMBLY, "declaring_type_token": owner, "name": name,
                "metadata_token": f"0x060000{rid:02x}", "signature_hex": sig,
                "is_static": False, "is_virtual": False, "body_status": "decoded",
                "exception_handlers": [], **props}

    def op(table, rid, **props):
        return {"kind": "metadata_token", "table": table, "rid": rid, **props}

    index = {"classes": [
        cls("DamageReceiver", OWNER,
            field_metadata=[{"name": "OnDamageTaken", "static": False, "metadata_token": FIELD, "signature_hex": "061210"}]),
        cls("Handler", DELEGATE, base_type="System.MulticastDelegate"),
        cls("DamageInfo", DAMAGE),
        cls("LevelPlayerMotor", MOTOR),
    ]}
    methods = [method(DELEGATE, ".ctor", 1, "2002011c18"),
               method(DELEGATE, "Invoke", 2, "2001011214")]
    for m in methods:
        m.update(body_status="no_body", implementation_flags="miRuntime    True")
    for rid, accessor, member in [(3, "add", "Combine"), (4, "remove", "Remove")]:
        methods.append(method(OWNER, accessor + "_OnDamageTaken", rid, "2001011210",
                              local_signature_hex="070212101210", instructions=[
            {"offset": 2, "opcode": "ldflda", "operand": op("Field", 2, declaring_type_token=OWNER)},
            {"offset": 8, "opcode": "call", "operand": op("MemberRef", rid,
                symbol="System.Delegate::" + member, signature_hex=b.DELEGATE_SIG,
                scope_assembly="mscorlib", scope_public_key_token=b.CORE_TOKEN)},
            {"offset": 12, "opcode": "castclass", "operand": op("TypeDef", 4)},
            {"offset": 16, "opcode": "call", "operand": op("MethodSpec", 8,
                declaring_symbol=b.CAS, signature_hex=b.CAS_SIG, instantiation_hex="0a011210",
                scope_assembly="mscorlib", scope_public_key_token=b.CORE_TOKEN)},
            {"offset": 20, "opcode": "bne.un", "operand": 2},
        ]))
    methods += [
        method(MOTOR, "OnDamageTaken", 5, "2001011214"),
        method(MOTOR, "OnAwake", 6, "200001", instructions=[
            {"opcode": "ldftn", "operand": op("MethodDef", 5)},
            {"opcode": "newobj", "operand": op("MethodDef", 1)},
            {"opcode": "callvirt", "operand": op("MethodDef", 3)},
        ]),
    ]
    return index, methods


class BindingTests(unittest.TestCase):
    def cli(self, edit=lambda i, m: None):
        index, methods = fixture()
        edit(index, methods)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a, m = root / "types.json", root / "methods.jsonl"
            a.write_text(json.dumps(index))
            m.write_text("".join(json.dumps(row) + "\n" for row in methods))
            return subprocess.run([sys.executable, str(CLI), str(a), str(m)],
                                  text=True, capture_output=True, check=False)

    def test_descriptor_only(self):
        result = self.cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        descriptor = json.loads(result.stdout)
        self.assertEqual(descriptor["add"]["compare_exchange_methodspec"], "0x2b000008")
        self.assertEqual(descriptor["delegate_type"], DELEGATE)
        self.assertEqual(descriptor["target_method"], "0x06000005")
        self.assertNotIn("instructions", result.stdout)
        self.assertNotIn("offset", result.stdout)

    def test_wrong_scope_key_generic_instantiation_or_cast(self):
        for key, value in [("scope_assembly", "Other"), ("scope_public_key_token", None),
                           ("signature_hex", "0000"), ("instantiation_hex", "0a011214")]:
            with self.subTest(key=key):
                result = self.cli(lambda i, m: m[2]["instructions"][3]["operand"].update({key: value}))
                self.assertEqual(result.returncode, 1, result)
                self.assertEqual(result.stdout, "")
        result = self.cli(lambda i, m: m[2]["instructions"][2]["operand"].update(rid=5))
        self.assertEqual(result.returncode, 1, result)
        self.assertIn("cast token mismatch", result.stderr)

    def test_missing_methodspec_data_rejected(self):
        def remove(i, methods):
            for key in ("declaring_symbol", "scope_assembly", "scope_public_key_token", "instantiation_hex"):
                del methods[2]["instructions"][3]["operand"][key]
        result = self.cli(remove)
        self.assertEqual(result.returncode, 1)
        self.assertIn("unverified scoped runtime binding", result.stderr)

    def test_wrong_callback_and_duplicate_receiver(self):
        result = self.cli(lambda i, m: m[4].update(signature_hex="2001011210"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("callback", result.stderr)
        result = self.cli(lambda i, m: i["classes"].append(copy.copy(i["classes"][0])))
        self.assertEqual(result.returncode, 1)
        self.assertIn("ambiguous", result.stderr)


    def test_exact_accessor_loop_rejects_load_and_retry_changes(self):
        names = ("ldarg.0 ldfld stloc.0 ldloc.0 stloc.1 ldarg.0 ldflda ldloc.1 ldarg.1 "
                 "call castclass ldloc.0 call stloc.0 ldloc.0 ldloc.1 bne.un ret").split()
        records = [dict(opcode=op, offset=n, operand=None) for n, op in enumerate(names)]
        records[1]["operand"] = dict(kind="metadata_token", table="Field", rid=2, declaring_type_token=OWNER)
        records[-2]["operand"] = 3
        b.exact_accessor_loop(records, OWNER, FIELD)
        records[-2]["operand"] = 0
        with self.assertRaisesRegex(ValueError, "stack state"):
            b.exact_accessor_loop(records, OWNER, FIELD)
        records[-2]["operand"] = 3
        records[1]["operand"]["rid"] = 10
        with self.assertRaisesRegex(ValueError, "different field"):
            b.exact_accessor_loop(records, OWNER, FIELD)

    def test_emitter_requires_a_native_delegate_typedef(self):
        self.assertIn("cup_damage_event_remove(event, handler)", b.emit_accessors({"delegate_type": DELEGATE}))
        with self.assertRaises(ValueError):
            b.emit_accessors({"delegate_type": "wrong"})


if __name__ == "__main__":
    unittest.main()
