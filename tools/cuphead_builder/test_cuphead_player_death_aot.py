"""Check exact LevelInit virtual method-pointer and delegate bytecode lowering."""
import os
from pathlib import Path
import shlex
import tempfile
import unittest
from tools.cuphead_builder import cuphead_arm11_aot as aot


def fixture():
    shapes={0x020009d2:"AbstractPlayerController",0x020009dd:"ArcadePlayerController",
        0x02000a1d:"LevelPlayerController",0x02000a99:"PlanePlayerController",
        0x02000ad3:"PlayerStatsManager",0x02000ada:"OnPlayerDeathHandler"}
    methods={0x060012c4:{}}
    def rec(method,owner,name,sig,steps):
        methods[method]=dict(assembly="Assembly-CSharp.dll",declaring_type_token=f"0x{owner:08x}",
            type=shapes[owner],name=name,signature_hex=sig,is_static=False,is_virtual=False,
            body_status="decoded",exception_handlers=[],instructions=[
                dict(offset=i,opcode=op,bytes=b,operand=v) for i,op,b,v in steps])
    def m(rid,symbol):
        return dict(kind="metadata_token",table="MethodDef",rid=rid,symbol=symbol)
    rec(0x06003b11,0x020009d2,"get_stats","200012ab4c",
        [(1,"ldnull","14",None),(2,"ret","2a",None)])
    rec(0x06003b31,0x020009d2,"LevelInit","20010111ab20",[
        (0x2121cc,"ldarg.0","02",None),
        (0x2121cd,"call","28113b0006",m(0x3b11,"AbstractPlayerController::get_stats")),
        (0x2121d2,"ldarg.0","02",None),(0x2121d3,"dup","25",None),
        (0x2121d4,"ldvirtftn","fe07353b0006",m(0x3b35,"AbstractPlayerController::OnDeath")),
        (0x2121da,"newobj","7307430006",m(0x4307,"OnPlayerDeathHandler::.ctor")),
        (0x2121df,"callvirt","6fbd420006",m(0x42bd,"PlayerStatsManager::add_OnPlayerDeathEvent")),
        (0x2121e4,"ret","2a",None)])
    # Stand-in endpoint only for object compilation, never executed.
    rec(0x060042bd,0x02000ad3,"add_OnPlayerDeathEvent","20010112ab68",[(1,"ret","2a",None)])
    targets={0x020009dd:0x06003b90,0x02000a1d:0x06003d64,0x02000a99:0x06004105}
    for tag,method in targets.items():
        rec(method,tag,"OnDeath","20010111ab20",[(1,"ret","2a",None)])
    proof=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,call_offset=1,
        player_death_slot=dict(caller=0x06003b31,sites=(0x2121d4,0x2121da,0x2121df),declaration=0x06003b35,
            targets=targets,delegate=0x02000ada,ctor=0x06004307,invoke=0x06004308,event_add=0x060042bd,
            signature_hex="20010111ab20",covers_event_slot_runtime=False,covers_callback_execution=False))
    options=dict(enum32={"0x02000ac8":"08"},ref_types={f"0x{k:08x}":v for k,v in shapes.items()},
        base_prefixes={f"0x{k:08x}":"0x020009d2" for k in targets},unity_registry=True,player_find_proof=proof)
    return methods,options


class PlayerDeathAotTests(unittest.TestCase):
    def test_exact_closure_and_installer_abi(self):
        methods,options=fixture()
        source=aot.emit_c(methods,[0x06003b31],**options)
        self.assertIn("cup_player_death_resolve(self,&death_binding)",source)
        self.assertIn("cup_player_death_delegate_new(self,&death_binding)",source)
        self.assertIn("cup_install_original_player_death_targets",source)
        self.assertIn("{0x02000a1du,0x06003d64u,cup_aot_06003d64}",source)
        if os.getenv("ARM11_CC"):
            with tempfile.TemporaryDirectory() as tmp:
                aot.compile_object(source,Path(tmp)/"closure.o",shlex.split(os.environ["ARM11_CC"]))
        methods[0x06003b31]["instructions"][5]["operand"]["rid"]=0x4306
        with self.assertRaisesRegex(aot.Unsupported,"delegate construction"):
            aot.emit_c(methods,[0x06003b31],**options)
