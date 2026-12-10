"""Focused raw metadata fixture for the original AddChild dispatch gate."""
import copy
import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

try:
    from . import cuphead_platform_virtual_slot as slot
except ImportError:
    import cuphead_platform_virtual_slot as slot


def link(row, table="TypeDef", rid=1):
    return NS(row=row, row_index=rid, table=NS(name=table))


def typedef(name, parent=None, abstract=False, namespace=""):
    return NS(TypeName=name, TypeNamespace=namespace, Extends=link(parent, rid=0 if parent is None else 1),
              Flags=NS(tdAbstract=abstract), MethodList=[])


def method(name="AddChild", new=False, abstract=False, sig=slot.SIGNATURE):
    return NS(Name=name, Signature=sig, Rva=0 if abstract else 100,
              Flags=NS(mdVirtual=True, mdStatic=False, mdFinal=False, mdNewSlot=new,
                       mdReuseSlot=not new, mdAbstract=abstract),
              ImplFlags=NS(miIL=True, miManaged=True, miInternalCall=False))


def fixture():
    base, motor = typedef("LevelPlatform"), typedef("LevelPlayerMotor")
    inherited, override = typedef("Inherited", base), typedef("Override", base)
    abstract = typedef("Abstract", override, abstract=True)
    leaf = typedef("Leaf", abstract)
    origin, patch_method, src = method(new=True), method(), method("OnGrounded", sig=b"\x20\x00\x01")
    base.MethodList = [link(origin, "MethodDef")]
    override.MethodList = [link(patch_method, "MethodDef")]
    motor.MethodList = [link(src, "MethodDef")]
    types = [typedef("Unrelated")] * (slot.MOTOR & 0xffffff)
    # Distinct raw rows, even when unrelated placeholder names are irrelevant.
    types = [copy.copy(t) for t in types]
    types[(slot.OWNER & 0xffffff)-1] = base
    types[(slot.MOTOR & 0xffffff)-1] = motor
    types.extend([inherited, override, abstract, leaf])
    definitions = [None] * (slot.GROUNDED & 0xffffff)
    definitions[(slot.DECLARATION & 0xffffff)-1] = origin
    definitions[(slot.GROUNDED & 0xffffff)-1] = src
    definitions.append(patch_method)
    transform = typedef("Transform", namespace="UnityEngine")
    transform.ResolutionScope = link(NS(Name="UnityEngine.CoreModule", PublicKey=b""), "AssemblyRef")
    tables = NS(Assembly=NS(rows=[NS(Name="Assembly-CSharp")]), TypeDef=NS(rows=types),
                TypeRef=NS(rows=[None, None, transform]), MethodDef=NS(rows=definitions),
                StandAloneSig=NS(rows=[NS(Signature=bytes.fromhex("07011290f0"))]),
                MethodImpl=NS(rows=[]))
    record = dict(assembly="Assembly-CSharp.dll", metadata_token="0x06003db0", name="OnGrounded",
                  declaring_type_token="0x02000a1f", type="LevelPlayerMotor", rva=100,
                  signature_hex="200001", body_status="decoded", exception_handlers=[],
                  local_signature_hex="07011290f0", instructions=[
                      dict(offset=slot.OFFSET, opcode="callvirt", bytes="6ff20f0006",
                           operand=dict(table="MethodDef", rid=0xff2, symbol="LevelPlatform::AddChild"))
                  ])
    ins = NS(offset=slot.OFFSET, opcode=NS(name="callvirt"), operand=NS(value=slot.DECLARATION),
             get_bytes=lambda: bytes.fromhex("6ff20f0006"))
    body = NS(exception_handlers=[], local_var_sig_tok=NS(table=0x11, rid=1), instructions=[ins])
    return tables, record, body, base, override, patch_method, origin


class PlatformVirtualSlotTests(unittest.TestCase):
    def test_raw_scope_inheritance_and_abstract_receiver(self):
        tables, record, body, *_ = fixture()
        md = NS(game=NS(net=NS(mdtables=tables)), close=lambda: None)
        with patch.object(slot, "Metadata", return_value=md), patch.object(slot, "CilMethodBody", return_value=body), \
                patch.object(slot, "_DnfileMethodBodyReader", return_value=None):
            p = slot.prove_original_platform_addchild("fixture", record)
            end = slot.MOTOR
            self.assertEqual(p, dict(offset=slot.OFFSET, declaration=slot.DECLARATION,
                                    targets={slot.OWNER: slot.DECLARATION, end+1: slot.DECLARATION,
                                             end+2: slot.GROUNDED+1, end+4: slot.GROUNDED+1},
                                    abstract_receiver_types=(end+3,)))
            record["instructions"][0]["bytes"] = "2a"
            with self.assertRaisesRegex(slot.PlatformSlotError, "instructions differ"):
                slot.prove_original_platform_addchild("fixture", record)

    def test_refuses_newslot_hiding_and_explicit_slot_redirect(self):
        tables, _, _, _, override, override_method, origin = fixture()
        override_method.Flags.mdNewSlot = True
        override_method.Flags.mdReuseSlot = False
        with self.assertRaisesRegex(slot.PlatformSlotError, "hiding"):
            slot.prove_slot_tables(tables)
        override_method.Flags.mdNewSlot = False
        override_method.Flags.mdReuseSlot = True
        tables.MethodImpl.rows.append(NS(Class=link(override), MethodDeclaration=link(origin, "MethodDef"),
                                        MethodBody=link(override_method, "MethodDef")))
        with self.assertRaisesRegex(slot.PlatformSlotError, "explicit MethodImpl"):
            slot.prove_slot_tables(tables)

    def test_refuses_wrong_core_scope_and_duplicate_declaration(self):
        tables, _, _, base, _, _, origin = fixture()
        scope = tables.TypeRef.rows[2].ResolutionScope.row
        scope.Name = "UnityEngine"
        with self.assertRaisesRegex(slot.PlatformSlotError, "argument scope"):
            slot.prove_slot_tables(tables)
        scope.Name = "UnityEngine.CoreModule"
        duplicate = copy.deepcopy(origin)
        tables.MethodDef.rows.append(duplicate)
        base.MethodList.append(link(duplicate, "MethodDef"))
        with self.assertRaisesRegex(slot.PlatformSlotError, "duplicate exact"):
            slot.prove_slot_tables(tables)

    def test_fresh_original_raw_binding_if_available(self):
        audit, dll = (os.getenv(k) for k in ("CUPHEAD_PRIVATE_AUDIT", "CUPHEAD_ORIGINAL_GAME_ASSEMBLY"))
        if not (audit and dll):
            self.skipTest("fresh original managed audit and raw DLL required")
        try:
            from .cuphead_arm11_aot import read_methods
        except ImportError:
            from cuphead_arm11_aot import read_methods
        dataset = read_methods(Path(audit) / "CUPHEAD-MANAGED-METHODS.jsonl", "Assembly-CSharp.dll")
        p = slot.prove_original_platform_addchild(Path(dll), dataset[slot.GROUNDED])
        self.assertEqual(p["targets"][slot.OWNER], slot.DECLARATION)
        self.assertEqual(len(p["targets"]) + len(p["abstract_receiver_types"]), 15)
        self.assertEqual(len(set(p["targets"].values())), 7)
