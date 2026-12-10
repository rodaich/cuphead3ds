"""The factory lowers only the verified original world-position site."""
import unittest

try:
    from . import cuphead_arm11_aot as aot, cuphead_player_spawn_position_proof as bind
    from .test_cuphead_player_factory_cast import fixture, CURRENT, FACTORY
except ImportError:
    import cuphead_arm11_aot as aot
    import cuphead_player_spawn_position_proof as bind
    from test_cuphead_player_factory_cast import fixture, CURRENT, FACTORY


class SpawnPositionEmissionTests(unittest.TestCase):
    def test_factory_binding_is_not_generic_transform_mutation(self):
        methods,opts,proof=fixture()
        t,v="0x01000003","0x01000008"
        opts["ref_types"][t]="UnityEngine.Transform"
        opts["external_types"].update({t:"UnityEngine.Transform",v:"UnityEngine.Vector3"})
        opts["value_types"][v]=12
        q="0x010000aa"
        opts["value_types"][q]=16
        opts["external_types"][q]="UnityEngine.Quaternion"
        opts["vector2_math"]="0x0100000b"
        opts["camera_values"]={"UnityEngine.Vector3":v,"UnityEngine.Quaternion":q}
        methods[CURRENT]["signature_hex"]="0000120d"
        del proof["factory_retro_cast"]
        proof["factory_spawn_position"]={"offset":0x211ce5,"member":0x17c,
                     "core_wrapper":0x0600113b,"core_native":0x0600113d}

        def engine(op,rid,sig):
            return dict(kind="metadata_token",table="MemberRef",rid=rid,symbol=op,signature_hex=sig,
                        scope_assembly="UnityEngine.CoreModule",scope_public_key_token="")
        set_position=engine("UnityEngine.Transform::set_position",0x17c,"2001011121")
        self.assertTrue(bind.setter_operand(set_position))
        get_transform=dict(kind="metadata_token",table="MethodDef",rid=CURRENT&0xffffff,symbol="Test::transform")
        methods[FACTORY]["instructions"]=[
            dict(offset=loc,opcode=op,operand=arg) for loc,op,arg in (
            (0x211cda,"call",get_transform),(0x211cdf,"ldarg.1",None),
            (0x211ce0,"call",engine("UnityEngine.Vector2::op_Implicit",0x1f6,"00011121112d")),
            (0x211ce5,"callvirt",set_position),(0x211cea,"ldnull",None),(0x211ceb,"ret",None))]
        src=aot.emit_c(methods,[FACTORY],player_find_proof=proof,**opts)
        self.assertIn("cup_u_set_spawn_root_position(p_0,",src)
        self.assertIn(".w[2] = 0u",src)
        set_position["scope_assembly"]="Assembly-CSharp"
        self.assertFalse(bind.setter_operand(set_position))
        with self.assertRaisesRegex(aot.Unsupported,"requires exact Transform and Vector3"):
            aot.emit_c(methods,[FACTORY],player_find_proof=proof,**opts)
