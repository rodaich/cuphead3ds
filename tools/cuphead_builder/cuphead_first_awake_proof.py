"""Bind the real first serialized scene to CupheadStartScene.Awake."""
from hashlib import sha256

from tools.cuphead_builder.cuphead_collision_layout import blob, rows, table_name, type_name
from tools.cuphead_builder.cuphead_transform_list_proof import GAME, at, exact_body

OWNER,AWAKE,START,INIT=0x020003ee,0x06000d9b,0x06000d9c,0x06000d92
RATE=0x0a00065d
RATE_OFFSET=0x8ca4c
DIGEST="7e48d2aa06e9ec3b7972e8fbad6181f722c6c11f2f78fc5916323a2d8187e4a4"


def need(ok,label):
    if not ok:
        raise ValueError(label)


def source_receiver(plan,assembly_digest):
    scene=plan.get("scene")
    scripts=plan.get("scripts")
    need(plan.get("schema")=="cuphead-original-boot-scene-v1" and
         plan.get("original_assembly_sha256")==assembly_digest and isinstance(scene,dict) and
         type(scene.get("build_index")) is int and scene["build_index"]==0 and
         scene.get("serialized_level")=="level0" and plan.get("runtime_init_candidates")==[] and
         isinstance(scripts,list) and len(scripts)==1,"first_awake_wrong_source_scene")
    script,=scripts
    ident=script.get("script")
    need(isinstance(ident,(tuple,list)) and len(ident)==3 and ident[0] in (GAME,"Assembly-CSharp") and
         tuple(ident[1:])==("","CupheadStartScene") and
         script.get("lookup")=="game_type_found" and type(script.get("component_path_id")) is int and
         script["component_path_id"]!=0,"first_awake_wrong_scene_receiver")
    callbacks=script.get("candidate_methods") or ()
    need(all(sum(m.get("method")==tok and m.get("message")==msg and
                 m.get("declaring_type")==OWNER and m.get("plain_instance_void") is True for m in callbacks)==1
             for tok,msg in ((AWAKE,"Awake"),(START,"Start"))),"first_awake_scene_messages_unverified")
    # Source identity, not dispatch order/activation evidence.
    return script["component_path_id"]


def verify_awake(record):
    code=record["instructions"]
    need(tuple(record.get(k) for k in ("assembly","declaring_type_token","name","signature_hex",
                                       "is_static","exception_handlers"))==
         (GAME,"0x020003ee","Awake","200001",False,[]) and
         sha256(bytes.fromhex("".join(i["bytes"] for i in code))).hexdigest()==DIGEST and
         [(i["offset"],i["opcode"]) for i in code]==
         [(0x8ca4a,"ldc.i4.s"),(RATE_OFFSET,"call"),(0x8ca51,"ldc.i4.1"),(0x8ca52,"call"),(0x8ca57,"ret")],
         "first_awake_original_body_unverified")
    o=code[1]["operand"]
    target=code[3]["operand"]
    need(code[0]["operand"]==60 and
         tuple(o.get(k) for k in ("kind","table","rid","symbol","signature_hex","scope_assembly",
                                  "scope_public_key_token"))==
         ("metadata_token","MemberRef",RATE&0xffffff,"UnityEngine.Application::set_targetFrameRate",
          "00010108","UnityEngine.CoreModule","") and
         (target.get("table"),target.get("rid"),target.get("symbol"))==
         ("MethodDef",INIT&0xffffff,"Cuphead::Init"),"first_awake_original_calls_unverified")


def receipt():
    return {"receiver":OWNER,"awake":AWAKE,"rate":RATE,"rate_offset":RATE_OFFSET,"init":INIT}


def prove_first_awake(md,methods,plan,assembly_digest):
    source_receiver(plan,assembly_digest)
    verify_awake(methods[AWAKE])
    t=md.game.net.mdtables
    need(len(rows(t,"Assembly"))==1 and str(at(t,"Assembly",1).Name)=="Assembly-CSharp" and
         type_name(at(t,"TypeDef",OWNER&0xffffff))=="CupheadStartScene","first_awake_wrong_metadata_owner")
    exact_body(md.game,methods,OWNER&0xffffff,AWAKE&0xffffff,"Awake","200001",edges={1:RATE,3:INIT})
    member=at(t,"MemberRef",RATE&0xffffff)
    need(str(member.Name)=="set_targetFrameRate" and blob(member.Signature).hex()=="00010108" and
         table_name(member.Class)=="TypeRef" and type_name(member.Class.row)=="UnityEngine.Application",
         "first_awake_wrong_engine_ref")
    _,owner,module=md.resolve_ref(t,member.Class.row)
    need(module=="UnityEngine.CoreModule" and sum(str(i.row.Name)=="set_targetFrameRate" and
         blob(i.row.Signature).hex()=="00010108" and i.row.Flags.mdStatic for i in owner.MethodList)==1,
         "first_awake_wrong_engine_overload")
    return receipt()
