"""Synthetic serialized IDs and fixed method-shape validation; no game assets."""
import unittest
try:
    from .cuphead_original_player_spawn import OriginalSpawnError, private_original_solo_spawn
    from .cuphead_player_template import plan_private_player_template
    from .test_player_template import fixture
except ImportError:
    from cuphead_original_player_spawn import OriginalSpawnError, private_original_solo_spawn
    from cuphead_player_template import plan_private_player_template
    from test_player_template import fixture


def methods():
    def ins(op, operand=None, rid=None, symbol=None):
        value=operand if symbol is None else {"table":operand,"rid":rid,"symbol":symbol}
        return {"opcode":op,"operand":value}

    a=[
        ins("ldsfld","Field",18626,"PlayerManager::Multiplayer"),ins("brfalse",5),
        ins("ldarg.0"),ins("ldfld","Field",0x1bfb,"Level::allowMultiplayer"),ins("brfalse",5),
        ins("ldarg.0"),ins("ldfld","Field",0x1bfa,"Level::playerMode"),
        ins("ldc.i4.1"),ins("bne.un",12),ins("ldarg.0"),
        ins("ldfld","Field",7191,"Level::player1PlaneSpawnPos"),ins("br",16),
        ins("ldarg.0"),ins("ldfld","Field",0x1bff,"Level::spawns"),
        ins("ldfld","Field",0x1c44,"Spawns::playerOneSingle"),
        ins("call","MemberRef",0x1f6,"UnityEngine.Vector2::op_Implicit"),ins("stloc.s"),
        ins("call","MemberRef",509,"UnityEngine.Vector2::op_Implicit"),ins("ldarg.0"),
        ins("ldfld","Field",0x1bfa,"Level::playerMode"),
        ins("call","MethodDef",15119,"AbstractPlayerController::Create"),ins("stelem.ref"),
    ]
    b=[ins("ldarg.2"),ins("switch",["3","8","9"]),ins("br",3),
       ins("call","MethodDef",4713,"Level::get_Current"),
       ins("ldfld","Field",0x1bf8,"Level::LevelResources"),
       ins("ldfld","Field",0x1c8c,"LevelResources::levelPlayer"),
       ins("call","MethodSpec",642,"Instantiate")]
    def record(owner,name,token,sig,ops):
        return dict(assembly="Assembly-CSharp.dll",type=owner,name=name,metadata_token=token,
                    signature_hex=sig,body_status="decoded",instructions=[
                        dict(row,offset=i) for i,row in enumerate(ops)])
    return (record("Level","CreatePlayers","0x060012c4","200001",a),
            record("AbstractPlayerController","Create","0x06003b0f","000312a74811ab20112d11ab40",b))


def inputs():
    g=fixture()[0]
    l=g["objects"][0]
    l["fields"].update(playerMode=0,allowMultiplayer=1,
                       spawns={"playerOne":{"x":0.0,"y":999.0},
                               "playerOneSingle":{"x":-0.0,"y":7.5}})
    return g,plan_private_player_template(g),*methods()


class OriginalPlayerSpawnTests(unittest.TestCase):
    def test_link_and_authored_solo_not_multiplayer_point(self):
        graph, template, c, f = inputs()
        a=private_original_solo_spawn(graph,template,c,f)
        self.assertEqual(a["source_prefab_controller"],template["source_controller"])
        self.assertEqual(a["authored_xy_binary32"], (0x80000000,0x40f00000))
        self.assertTrue(a["requires_runtime_multiplayer_false"])
        self.assertFalse(a["covers_runtime_spawn"])
        graph["objects"][0]["fields"]["allowMultiplayer"]=False
        self.assertFalse(private_original_solo_spawn(graph,template,c,f)["requires_runtime_multiplayer_false"])

    def test_never_fallback_to_other_spawn(self):
        g,t,c,f=inputs()
        g["objects"][0]["fields"]["spawns"].pop("playerOneSingle")
        with self.assertRaisesRegex(OriginalSpawnError,"vector_unverified"):
            private_original_solo_spawn(g,t,c,f)
        g["objects"][0]["fields"]["playerMode"]=1
        with self.assertRaisesRegex(OriginalSpawnError,"outside_on_foot"):
            private_original_solo_spawn(g,t,c,f)

    def test_reject_template_identity_and_branch_changes(self):
        g,t,c,f=inputs()
        t["source_controller"]=("resources.assets",777,"MonoBehaviour")
        with self.assertRaisesRegex(OriginalSpawnError,"levelPlayer_mismatch"):
            private_original_solo_spawn(g,t,c,f)
        g,t,c,f=inputs()
        c["instructions"][4]["operand"]=9
        with self.assertRaisesRegex(OriginalSpawnError,"flow_unverified"):
            private_original_solo_spawn(g,t,c,f)

    def test_wrong_factory_method_spec_and_binary32(self):
        g,t,c,f=inputs()
        f["instructions"][6]["operand"]["rid"]=643
        with self.assertRaisesRegex(OriginalSpawnError,"factory_unverified"):
            private_original_solo_spawn(g,t,c,f)
        g,t,c,f=inputs()
        f["instructions"][1]["operand"][0]="8"
        with self.assertRaisesRegex(OriginalSpawnError,"factory_unverified"):
            private_original_solo_spawn(g,t,c,f)
        g,t,c,f=inputs()
        g["objects"][0]["fields"]["spawns"]["playerOneSingle"]["x"]=0.1
        with self.assertRaisesRegex(OriginalSpawnError,"not_binary32"):
            private_original_solo_spawn(g,t,c,f)


if __name__=="__main__":
    unittest.main()
