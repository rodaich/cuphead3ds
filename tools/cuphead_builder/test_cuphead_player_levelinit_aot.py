"""The exact original factory emits per-actor LevelInit dispatch, never the base."""
import unittest

try:
    from . import cuphead_arm11_aot as aot
    from .test_cuphead_player_factory_cast import fixture, CURRENT, FACTORY, CONTROLLER
except ImportError:
    import cuphead_arm11_aot as aot
    from test_cuphead_player_factory_cast import fixture, CURRENT, FACTORY, CONTROLLER


class FactoryLevelInitEmissionTests(unittest.TestCase):
    def test_selects_all_exact_concrete_targets_and_no_base(self):
        methods,opts,proof=fixture()
        tag_names={"0x02000a1d":"LevelPlayerController","0x02000a99":"PlanePlayerController",
                   "0x020009dd":"ArcadePlayerController"}
        opts["ref_types"].update(tag_names)
        opts["base_prefixes"].update({tag:CONTROLLER for tag in tag_names})
        del proof["factory_retro_cast"]
        proof["factory_instantiate"]={0x211c9a:(0x282,0x02000a1d),0x211cb4:(0x283,0x02000a99),
                                      0x211cce:(0x284,0x020009dd)}
        slots={0x02000a1d:0x06003d63,0x02000a99:0x06004102,0x020009dd:0x06003b8f}
        proof["factory_levelinit"]={"offset":0x211cf3,"declaration":0x06003b31,"targets":slots}
        methods[CURRENT]["signature_hex"]="000012a748"

        def method(op,rid):
            return dict(kind="metadata_token",table="MethodDef",rid=rid&0xffffff,symbol=op)

        for tag,callee in [(0x020009d2,0x06003b31),*slots.items()]:
            token=f"0x{tag:08x}"
            methods[callee]=dict(assembly="Assembly-CSharp.dll",name="LevelInit",declaring_type_token=token,
                    type=opts["ref_types"][token],signature_hex="20010111ab20",is_static=False,
                    body_status="decoded",exception_handlers=[],instructions=[dict(opcode="ret",offset=1,operand=None)])
        methods[FACTORY]["instructions"]=[dict(offset=loc,opcode=op,operand=arg) for loc,op,arg in (
            (0x211cf0,"call",method("Test::create",CURRENT)),(0x211cf2,"ldarg.0",None),
            (0x211cf3,"callvirt",method("AbstractPlayerController::LevelInit",0x06003b31)),
            (0x211cf8,"ldnull",None),(0x211cf9,"ret",None))]
        src=aot.emit_c(methods,[FACTORY],player_find_proof=proof,**opts)
        self.assertIn("cup_u_is_registered_component(p_0,tag)",src)
        for tag,callee in slots.items():
            self.assertIn(f"case {tag:#010x}u: cup_aot_{callee:08x}(p_0,",src)
        self.assertNotIn("cup_aot_06003b31(",src)
        slots[0x02000a1d]=0x06003b31
        with self.assertRaisesRegex(aot.Unsupported,"invalid original player factory LevelInit"):
            aot.emit_c(methods,[FACTORY],player_find_proof=proof,**opts)
