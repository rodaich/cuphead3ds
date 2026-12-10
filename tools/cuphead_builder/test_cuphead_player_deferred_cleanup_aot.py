"""The bound original cleanup call must schedule, never finalize immediately."""
import unittest

try:
    from . import cuphead_arm11_aot as aot
except ImportError:
    import cuphead_arm11_aot as aot


class DeferredCleanupAotTests(unittest.TestCase):
    def test_requires_exact_wrapper_configuration(self):
        root=0x060012c4
        level,go,controller="0x02000491","0x01000012","0x020009d2"
        field=dict(kind="metadata_token",table="Field",rid=1,declaring_type_token=level,
                   symbol="Level::testOldPlayer")
        method=dict(kind="metadata_token",table="MemberRef",rid=0x16e,symbol="UnityEngine.Object::Destroy",
                    signature_hex="000101128205",scope_assembly="UnityEngine.CoreModule",scope_public_key_token="")
        instructions=[dict(opcode=op,operand=arg,offset=i+32) for i,(op,arg) in enumerate(
            (("ldarg.0",None),("ldfld",field),("call",method),("ret",None)))]
        record=dict(assembly="Assembly-CSharp.dll",type="Level",declaring_type_token=level,name="CreatePlayers",
                    is_static=False,signature_hex="200001",body_status="decoded",exception_handlers=[],
                    instructions=instructions)
        start=dict(original_find_player_controllers_verified=True,controller_type=int(controller,16),
                   call_offset=5,owner_read_offset=33)
        proof=dict(destroy_call_offset=34,owner_read_offset=33,delay_binary32=0,must_defer=True)
        opts=dict(fields={"0x04000001":dict(owner="Level",owner_token=level,symbol=field["symbol"],
                                           offset=0,object_size=4,signature_hex="061249")},
                  ref_types={level:"Level",controller:"AbstractPlayerController",go:"UnityEngine.GameObject"},
                  external_types={go:"UnityEngine.GameObject"},unity_registry=True,player_find_proof=start)
        with self.assertRaisesRegex(aot.Unsupported,"proved zero-delay deferred wrapper"):
            aot.emit_c({root:record},[root],**opts)
        with self.assertRaisesRegex(aot.Unsupported,"invalid original deferred"):
            aot.emit_c({root:record},[root],deferred_destroy_proof={**proof,"delay_binary32":1},**opts)
        src=aot.emit_c({root:record},[root],deferred_destroy_proof=proof,**opts)
        self.assertIn("cup_u_schedule_gameobject_destroy_zero_delay(p_0)",src)
        self.assertNotIn("cup_u_finalize_destroy",src)
