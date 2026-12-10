"""Authenticate the real landing stat dispatch and Steam initialization guard without executing either."""
import argparse
from pathlib import Path

try:
    from . import cuphead_arm11_aot as aot
    from .cuphead_collision_layout import Metadata, blob, identity, rows, table_name, type_name
    from .cuphead_transform_list_proof import at, exact_body, exact_method, TransformListProofError
except ImportError:
    import cuphead_arm11_aot as aot
    from cuphead_collision_layout import Metadata, blob, identity, rows, table_name, type_name
    from cuphead_transform_list_proof import at, exact_body, exact_method, TransformListProofError

GAME, STEAM = "Assembly-CSharp.dll","Assembly-CSharp-firstpass.dll"
INTERFACE, IMPLEMENTATION, ONLINE_MANAGER, STEAM_MANAGER = 0x9c5,0x9c6,0x9c7,0xc5f
SET_STAT_SIG = "20030111ab200e0c"
GUARD_OPS = "call brtrue ret ldarg.2 ldarg.3 call pop ret"
GUARD_EDGES = {0:0x06004ecd,5:0x0a000a97}
INITIALIZED_OPS = "call ldfld ret"
INITIALIZED_EDGES = {0:0x06004ecc,1:0x040051fc}
STEAM_INSTANCE_OPS = "ldsfld dup brtrue pop ldstr newobj call ret"
ONLINE_INSTANCE_OPS = "ldsfld brtrue newobj stsfld ldsfld ret"


class GroundSteamProofError(ValueError):
    pass


def need(ok, reason):
    if not ok:
        raise GroundSteamProofError(reason)


def verify_interface_slot(tables):
    iface, impl = (at(tables,"TypeDef",i) for i in (INTERFACE,IMPLEMENTATION))
    need(type_name(iface)=="OnlineInterface" and iface.Flags.tdInterface
         and type_name(impl)=="OnlineInterfaceSteam" and not impl.Flags.tdInterface,
         "ground_steam_wrong_type_identity")
    candidates=[entry for entry in rows(tables,"InterfaceImpl") if entry.Class.row is impl
                and table_name(entry.Interface)=="TypeDef" and entry.Interface.row is iface]
    need(len(candidates)==1 and not any(e.Class.row is impl for e in rows(tables,"MethodImpl")),
         "ground_steam_unverified_interface_dispatch")
    declaration=exact_method(tables,INTERFACE,0x3aa5,"SetStat",SET_STAT_SIG)
    target=exact_method(tables,IMPLEMENTATION,0x3ac9,"SetStat",SET_STAT_SIG)
    need(declaration.Flags.mdVirtual and declaration.Flags.mdAbstract and not declaration.Flags.mdStatic
         and int(declaration.Rva)==0 and target.Flags.mdVirtual and not target.Flags.mdAbstract
         and not target.Flags.mdStatic and target.Flags.mdPublic and int(target.Rva)>0
         and sum(str(e.row.Name)=="SetStat" and blob(e.row.Signature).hex()==SET_STAT_SIG for e in impl.MethodList)==1,
         "ground_steam_wrong_float_interface_slot")


def prove_ground_steam_guard(dll, folder):
    log=Path(folder)/"CUPHEAD-MANAGED-METHODS.jsonl"
    need(log.is_file(),"ground_steam_needs_canonical_audit")
    game=aot.read_methods(log,GAME)
    md=Metadata(Path(dll))
    try:
        pe=md.game
        t=pe.net.mdtables
        need(str(at(t,"Assembly",1).Name)=="Assembly-CSharp"
             and type_name(at(t,"TypeDef",0xa1f))=="LevelPlayerMotor"
             and type_name(at(t,"TypeDef",ONLINE_MANAGER))=="OnlineManager"
             and type_name(at(t,"TypeDef",STEAM_MANAGER))=="SteamManager",
             "ground_steam_wrong_source_assembly_or_owner")
        verify_interface_slot(t)
        raw,_=exact_body(pe,game,0xa1f,0x3db0,"OnGrounded","200001",
                         edges={98:0x06003ad6,99:0x06003ad7,101:0x06003cdd,102:0x06003b14,
                                105:0x040044c2,106:0x04004522,107:0x06003aa5})
        need([i.opcode.name for i in raw[98:108]]==["call","callvirt","ldarg.0","call","callvirt","ldstr",
                                                   "ldarg.0","ldfld","ldfld","callvirt"]
             and int(raw[107].offset)==0x21e6bb,"ground_steam_wrong_landing_site")
        for owner,rid,name,signature,static in (
                (ONLINE_MANAGER,0x429f,"instance","0612a71c",True),
                (ONLINE_MANAGER,0x42a0,"<Interface>k__BackingField","0612a714",False),
                (STEAM_MANAGER,0x51fa,"s_instance","0612b17c",True),
                (STEAM_MANAGER,0x51fc,"m_bInitialized","0602",False)):
            fld=at(t,"Field",rid)
            need(str(fld.Name)==name and bool(fld.Flags.fdStatic)==static
                 and blob(fld.Signature).hex()==signature
                 and any(e.row is fld for e in at(t,"TypeDef",owner).FieldList),"ground_steam_wrong_managed_state_field")
        exact_body(pe,game,ONLINE_MANAGER,0x3ad6,"get_Instance","000012a71c",ONLINE_INSTANCE_OPS,
                   {0:0x0400429f,2:0x06003ad5,3:0x0400429f,4:0x0400429f},{1:4})
        exact_body(pe,game,ONLINE_MANAGER,0x3ad7,"get_Interface","200012a714","ldarg.0 ldfld ret",{1:0x040042a0})
        exact_body(pe,game,ONLINE_MANAGER,0x3ad8,"set_Interface","20010112a714","ldarg.0 ldarg.1 stfld ret",
                   {2:0x040042a0})
        exact_body(pe,game,ONLINE_MANAGER,0x3ad9,"Init","200001","ldarg.0 newobj call ldarg.0 call callvirt ret",
                   {1:0x06003ab0,2:0x06003ad8,4:0x06003ad7,5:0x06003a97})
        exact_body(pe,game,IMPLEMENTATION,0x3ac9,"SetStat",SET_STAT_SIG,GUARD_OPS,GUARD_EDGES,{1:3})
        exact_body(pe,game,STEAM_MANAGER,0x4ecd,"get_Initialized","000002",INITIALIZED_OPS,INITIALIZED_EDGES)
        exact_body(pe,game,STEAM_MANAGER,0x4ecc,"get_Instance","000012b17c",STEAM_INSTANCE_OPS,
                   {0:0x040051fa,5:0x0a00042e,6:0x2b00027d},{2:7})
        member=at(t,"MemberRef",0xa97)
        need(str(member.Name)=="SetStat" and blob(member.Signature).hex()=="0002020e0c"
             and table_name(member.Class)=="TypeRef" and type_name(member.Class.row)=="Steamworks.SteamUserStats",
             "ground_steam_wrong_true_branch_target")
        scope=member.Class.row.ResolutionScope
        linked=md.load(md.directory/STEAM).net.mdtables
        actual=at(linked,"Assembly",1)
        need(table_name(scope)=="AssemblyRef" and str(actual.Name)=="Assembly-CSharp-firstpass"
             and identity(scope.row)==identity(actual) and not identity(actual)[-1]
             and type_name(at(linked,"TypeDef",0x1b))=="Steamworks.SteamUserStats",
             "ground_steam_linked_stats_assembly_mismatch")
        actual_target=exact_method(linked,0x1b,0x2b8,"SetStat","0002020e0c")
        need(actual_target.Flags.mdStatic and int(actual_target.Rva)>0,"ground_steam_wrong_linked_overload")
        return {"original_steam_float_guard_authenticated":True,
                "false_branch_returns_after_lazy_guard":True,
                "true_branch_stats_service_bound":False,
                "original_startup_or_license_handling_proven":False,
                "runtime_offline_state_proven":False}
    finally:
        md.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("canonical_audit",type=Path)
    parser.add_argument("original_game_dll",type=Path)
    args=parser.parse_args()
    try:
        prove_ground_steam_guard(args.original_game_dll,args.canonical_audit)
    except (GroundSteamProofError,TransformListProofError) as exc:
        print(str(exc))
        return 2
    except Exception:
        print("ground_steam_preparation_failed")
        return 2
    print("PASS: original landing Steam stat guard and exact linked float overload; no stats sent")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
