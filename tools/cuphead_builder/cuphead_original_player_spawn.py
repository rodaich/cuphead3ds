"""Private source proof for the original Veggies solo on-foot spawn.

Does not change a game object or establish current runtime multiplayer state.
Use only in the local builder, never publish the returned identities or values.
"""
import math
import struct

try:
    from .cuphead_player_template import SCENE, identity
    from .cuphead_collision_layout import Metadata, blob, original_instruction, rows, table_name, type_name
    from .cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
except ImportError:
    from cuphead_player_template import SCENE, identity
    from cuphead_collision_layout import Metadata, blob, original_instruction, rows, table_name, type_name
    from cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader


class OriginalSpawnError(ValueError):
    """Only fixed diagnostic labels, never serialized values."""


def need(ok, reason):
    if not ok:
        raise OriginalSpawnError(reason)


def audited_spawn_methods(create_players, factory):
    """Check exact original managed paths, not a numerical reconstruction."""
    expected = ((create_players, "Level", "CreatePlayers", "0x060012c4", "200001"),
                (factory, "AbstractPlayerController", "Create", "0x06003b0f", "000312a74811ab20112d11ab40"))
    for row, owner, method, token, sig in expected:
        need(row.get("assembly")=="Assembly-CSharp.dll" and row.get("type")==owner
             and row.get("name")==method and row.get("metadata_token")==token
             and row.get("signature_hex")==sig and row.get("body_status")=="decoded",
             "original_spawn_managed_method_unverified")

    def compact(row):
        out = []
        for ins in row["instructions"]:
            operand = ins.get("operand")
            token = (operand.get("table"), operand.get("rid"), operand.get("symbol")) if isinstance(operand, dict) else None
            out.append((ins.get("opcode"), token))
        return out

    def one(haystack, sequence):
        return sum(haystack[i:i+len(sequence)] == sequence for i in range(len(haystack))) == 1

    create = compact(create_players)
    need(one(create, [("ldfld",("Field",0x1bff,"Level::spawns")),
                      ("ldfld",("Field",0x1c44,"Spawns::playerOneSingle")),
                      ("call",("MemberRef",0x1f6,"UnityEngine.Vector2::op_Implicit"))])
         and one(create, [("ldsfld",("Field",18626,"PlayerManager::Multiplayer")),
                          ("brfalse",None),("ldarg.0",None),
                          ("ldfld",("Field",0x1bfb,"Level::allowMultiplayer")),("brfalse",None)]),
         "original_solo_spawn_selection_unverified")
    # Original two multiplayer predicates must both route to the very same
    # on-foot/plane switch that reads the authored solo coordinates.
    instructions = create_players["instructions"]
    gate = next(i for i, op in enumerate(create)
                if op == ("ldsfld",("Field",18626,"PlayerManager::Multiplayer")))
    field = create.index(("ldfld",("Field",0x1c44,"Spawns::playerOneSingle")))
    need(field >= 9 and gate < field and instructions[gate+1]["operand"] == instructions[gate+4]["operand"]
         == instructions[field-9]["offset"] and create[field-9:field-5] == [
             ("ldarg.0",None),("ldfld",("Field",0x1bfa,"Level::playerMode")),
             ("ldc.i4.1",None),("bne.un",None)]
         and instructions[field-6]["operand"] == instructions[field-2]["offset"]
         and one(create[field+1:], [("call",("MemberRef",509,"UnityEngine.Vector2::op_Implicit")),
                                    ("ldarg.0",None),("ldfld",("Field",0x1bfa,"Level::playerMode")),
                                    ("call",("MethodDef",15119,"AbstractPlayerController::Create")),
                                    ("stelem.ref",None)]), "original_solo_spawn_flow_unverified")
    factory_ops = compact(factory)
    target=[("call",("MethodDef",4713,"Level::get_Current")),
            ("ldfld",("Field",0x1bf8,"Level::LevelResources")),
            ("ldfld",("Field",0x1c8c,"LevelResources::levelPlayer")),
            ("call",("MethodSpec",642,"Instantiate"))]
    instr=factory["instructions"]
    switch=instr[1].get("operand") if len(instr)>2 else None
    need(one(factory_ops,target) and factory_ops[:2]==[("ldarg.2",None),("switch",None)]
         and isinstance(switch,list) and len(switch)==3
         and str(switch[0])==str(instr[factory_ops.index(target[0])]["offset"]),
         "original_levelPlayer_factory_unverified")

def read_raw_spawn_methods(assembly):
    """Read the two exact bodies from the original dll; no full private IL export."""
    md=Metadata(assembly)
    try:
        t=md.game.net.mdtables
        defs, fields, types, specs=(rows(t,name) for name in ("MethodDef","Field","TypeDef","MethodSpec"))
        asm=rows(t,"Assembly")
        need(len(asm)==1 and str(asm[0].Name)=="Assembly-CSharp", "original_spawn_assembly_unverified")
        def row(table,rid):
            need(0<rid<=len(table),"original_spawn_metadata_unverified")
            return table[rid-1]
        methods, field_names = {}, {}
        for cls in types:
            owner=type_name(cls)
            for k, target in (("MethodList",methods),("FieldList",field_names)):
                for entry in getattr(cls,k):
                    target[entry.row_index]=owner
        component=row(types,0xa1d)
        level_resource=row(types,0x4a9)
        player_field=row(fields,0x1c8c)
        need(type_name(component)=="LevelPlayerController" and type_name(level_resource)=="LevelResources"
             and any(e.row is player_field for e in level_resource.FieldList)
             and str(player_field.Name)=="levelPlayer" and blob(player_field.Signature)==bytes.fromhex("0612a874")
             and not player_field.Flags.fdStatic,"original_spawn_prefab_type_unverified")
        spec=row(specs,0x282)
        need(blob(spec.Instantiation)==bytes.fromhex("0a0112a874")
             and table_name(spec.Method)=="MemberRef","original_spawn_instantiation_unverified")
        member=spec.Method.row
        need(str(member.Name)=="Instantiate" and blob(member.Signature)==bytes.fromhex("1001011e001e00")
             and table_name(member.Class)=="TypeRef","original_spawn_instantiate_member_unverified")
        _,unity_object,scope=md.resolve_ref(t,member.Class.row)
        need(scope=="UnityEngine.CoreModule" and type_name(unity_object)=="UnityEngine.Object"
             and sum(str(e.row.Name)=="Instantiate" and e.row.Flags.mdStatic
                     and blob(e.row.Signature)==blob(member.Signature) for e in unity_object.MethodList)==1,
             "original_spawn_instantiate_owner_unverified")
        audited=[]
        for rid,type_rid,name,static in ((0x12c4,0x491,"CreatePlayers",False),(0x3b0f,0x9d2,"Create",True)):
            m,cls=row(defs,rid),row(types,type_rid)
            need(str(m.Name)==name and bool(m.Flags.mdStatic)==static
                 and any(e.row is m for e in cls.MethodList),"original_spawn_method_scope_unverified")
            body=CilMethodBody(_DnfileMethodBodyReader(md.game,m))
            need(not body.exception_handlers,"original_spawn_method_handlers_unverified")
            audited.append({"assembly":"Assembly-CSharp.dll","type":type_name(cls),"name":name,
                            "metadata_token":f"{(0x06000000|rid):#010x}","signature_hex":blob(m.Signature).hex(),
                            "body_status":"decoded","instructions":[original_instruction(md.game,op,field_owners=field_names)
                            for op in body.instructions]})
            # MethodDef operands use their declaring type in the exact-site verifier.
            for op, dst in zip(body.instructions,audited[-1]["instructions"]):
                operand=dst["operand"]
                if isinstance(operand,dict) and operand["table"]=="MethodDef":
                    ref=operand["rid"]
                    operand["symbol"]=methods[ref]+"::"+str(row(defs,ref).Name)
        audited_spawn_methods(*audited)
        return tuple(audited)
    finally:
        md.close()


def _words(vec):
    need(isinstance(vec,dict) and set(vec)=={"x","y"}
         and all(type(vec[k]) is float and math.isfinite(vec[k]) for k in ("x","y")),
         "original_solo_spawn_vector_unverified")
    xy=(vec["x"],vec["y"])
    try:
        raw=struct.pack("<2f",*xy)
    except (OverflowError,struct.error):
        raise OriginalSpawnError("original_solo_spawn_vector_unverified") from None
    need(struct.unpack("<2f",raw)==xy, "original_solo_spawn_not_binary32")
    return struct.unpack("<2I",raw)


def private_original_solo_spawn(graph, template, create_players, factory, load_missing=None):
    """Exact original levelPlayer resource and authored solo XY; no runtime proof."""
    audited_spawn_methods(create_players, factory)
    scene=graph.get("scene",{})
    need(scene.get("scene_path")==SCENE and scene.get("build_index")==12 and graph.get("serialized_file")=="level12",
         "wrong_original_solo_spawn_scene")
    need(template.get("status")=="verified_original_player_template_structure"
         and template.get("covers_runtime_instantiation") is False, "original_spawn_template_unverified")
    closure=graph.get("external_closure")
    need(isinstance(closure,dict) and isinstance(closure.get("nodes"),list), "original_spawn_requires_full_graph")
    idx={}
    for n in [*({**x,"file":"level12"} for x in graph["objects"]),*closure["nodes"]]:
        file,pid,_=identity(n)
        need((file,pid) not in idx, "original_spawn_ambiguous_identity")
        idx[file,pid]=n

    def resolve(src,field,kind):
        rows=[r for r in src["references"] if r.get("field")==field]
        need(len(rows)==1, "original_spawn_reference_not_unique")
        row=rows[0]
        pid,fid=row.get("path_id"),row.get("file_id")
        state=row.get("status")
        need(type(pid) is int and pid!=0 and type(fid) is int and (
            (fid==0 and state=="resolved_local") or (fid>0 and state=="resolved_external"))
            and row.get("target_type")==kind,"original_spawn_invalid_reference")
        file=src["file"] if fid==0 else row.get("target_file")
        need(isinstance(file,str) and file, "original_spawn_invalid_reference")
        n=idx.get((file,pid))
        if n is None and load_missing is not None:
            n=load_missing(file,pid,kind)
            if n is not None:
                idx[file,pid]=n
        need(n is not None and identity(n)==(file,pid,kind),"original_spawn_target_unverified")
        return n

    def script(src,name):
        n=resolve(src,"/m_Script","MonoScript")
        fields=n.get("fields",{})
        return (fields.get("m_AssemblyName") in ("Assembly-CSharp","Assembly-CSharp.dll")
                and fields.get("m_Namespace")=="" and fields.get("m_ClassName")==name)

    local_candidates=[node for (file,_),node in idx.items() if file=="level12"
                      and node.get("type")=="MonoBehaviour"]
    # Established template identity is a necessary correlation, not proof by name.
    level_identity=template.get("source_level")
    matches=[node for node in local_candidates if identity(node)==level_identity]
    need(len(matches)==1, "original_spawn_level_unverified")
    level=matches[0]
    need(level.get("status") in ("decoded","script_generated") and script(level,"VeggiesLevel"),
         "original_spawn_level_state_unverified")
    resources=resolve(level,"/LevelResources","MonoBehaviour")
    need(identity(resources)==template.get("source_resources") and script(resources,"LevelResources"),
         "original_spawn_resources_mismatch")
    player=resolve(resources,"/levelPlayer","MonoBehaviour")
    need(identity(player)==template.get("source_controller") and script(player,"LevelPlayerController"),
         "original_spawn_levelPlayer_mismatch")
    owner=resolve(player,"/m_GameObject","GameObject")
    tree=template.get("owners")
    need(isinstance(tree,list) and tree and tree[0].get("owner")==identity(owner)
         and sum(c.get("identity")==identity(player) for c in tree[0].get("components",()))==1,
         "original_spawn_template_owner_mismatch")
    fields=level.get("fields",{})
    mode,allow=fields.get("playerMode"),fields.get("allowMultiplayer")
    need(type(mode) is int and mode==0, "original_spawn_outside_on_foot_mode")
    need(type(allow) in (bool,int) and allow in (0,1),"original_spawn_multiplayer_flag_unverified")
    spawns=fields.get("spawns")
    need(isinstance(spawns,dict),"original_spawn_fields_missing")
    return {"status":"verified_original_authored_solo_player_spawn",
            "source_level":identity(level),"source_resources":identity(resources),
            "source_prefab_controller":identity(player),"source_prefab_owner":identity(owner),
            "authored_xy_binary32":_words(spawns.get("playerOneSingle")),
            "requires_runtime_multiplayer_false":bool(allow),
            "covers_runtime_spawn":False, "covers_player_instantiation":False}
