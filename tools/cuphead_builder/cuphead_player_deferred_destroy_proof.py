"""Authenticate only the original zero-delay CreatePlayers destruction call."""
from pathlib import Path

try:
    from .cuphead_collision_layout import Metadata, rows, blob, table_name, type_name
    from .cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    from . import cuphead_arm11_aot as aot
    from .cuphead_player_find_binding import GAME, ROOT, prove_player_find_binding
except ImportError:
    from cuphead_collision_layout import Metadata, rows, blob, table_name, type_name
    from cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    import cuphead_arm11_aot as aot
    from cuphead_player_find_binding import GAME, ROOT, prove_player_find_binding

RID=0x16e


class OriginalDeferredDestroyError(ValueError):
    pass


def need(ok,reason):
    if not ok:
        raise OriginalDeferredDestroyError(reason)


def prove_zero_delay(ops,invoke_token):
    """A direct Unity wrapper with an explicit +0 seconds literal."""
    seq=[x for x in ops if x.opcode.name!="nop"]
    need([x.opcode.name for x in seq]==["ldc.r4","stloc.0","ldarg.0","ldloc.0","call","ret"],
         "player_destroy_unverified_zero_delay_wrapper")
    need(seq[0].get_bytes().hex()=="2200000000"
         and getattr(seq[4].operand,"value",None)==invoke_token,
         "player_destroy_wrong_delay_or_native_target")


def prove_original_deferred_destroy(dll,folder):
    prior=prove_player_find_binding(dll,folder)
    record=aot.read_methods(folder/"CUPHEAD-MANAGED-METHODS.jsonl",GAME)[ROOT]
    sequence=record.get("instructions",[])
    member=sequence[14].get("operand") if len(sequence)>14 else None
    need(isinstance(member,dict) and (member.get("kind"),member.get("table"),member.get("rid"),
         member.get("symbol"),member.get("scope_assembly"),member.get("scope_public_key_token"),
         member.get("signature_hex"))==
         ("metadata_token","MemberRef",RID,"UnityEngine.Object::Destroy","UnityEngine.CoreModule","","000101128205")
         and sequence[14].get("opcode")=="call"
         and sequence[13].get("offset")==prior["owner_read_offset"],"player_destroy_wrong_original_call")
    md=Metadata(Path(dll))
    try:
        t=md.game.net.mdtables
        links=rows(t,"MemberRef")
        need(len(links)>=RID,"player_destroy_missing_member")
        ref=links[RID-1]
        need(str(ref.Name)=="Destroy" and blob(ref.Signature).hex()=="000101128205"
             and table_name(ref.Class)=="TypeRef" and type_name(ref.Class.row)=="UnityEngine.Object",
             "player_destroy_wrong_scoped_member")
        core,obj,module=md.resolve_ref(t,ref.Class.row)
        need(module=="UnityEngine.CoreModule" and type_name(obj)=="UnityEngine.Object",
             "player_destroy_wrong_engine_owner")
        td=rows(core,"TypeDef")
        object_rid=next((i for i,entry in enumerate(td,1) if entry is obj),0)
        need(object_rid!=0,"player_destroy_engine_scope_missing")

        def methods(name,argc):
            out=[]
            for edge in obj.MethodList:
                item=edge.row
                sig=blob(item.Signature)
                if str(item.Name)!=name or not item.Flags.mdStatic or sig[:4]!=bytes((0,argc,1,0x12)):
                    continue
                token,end=aot.class_token_at(sig,4,allow_external=False)
                if int(token,16)==(0x02000000|object_rid) and sig[end:]==(b"" if argc==1 else b"\x0c"):
                    out.append(edge)
            return out

        wrapper,native=methods("Destroy",1),methods("Destroy",2)
        need(len(wrapper)==1 and len(native)==1 and native[0].row.ImplFlags.miInternalCall
             and int(native[0].row.Rva)==0 and int(wrapper[0].row.Rva)>0,
             "player_destroy_wrong_engine_overloads")
        pe=md.load(md.directory/"UnityEngine.CoreModule.dll")
        body=CilMethodBody(_DnfileMethodBodyReader(pe,wrapper[0].row))
        local=body.local_var_sig_tok
        slots=rows(core,"StandAloneSig")
        need(not body.exception_handlers and local is not None and local.table==0x11
             and 0<local.rid<=len(slots) and blob(slots[local.rid-1].Signature).hex()=="07010c",
             "player_destroy_unverified_clr_locals_or_handlers")
        prove_zero_delay(body.instructions,0x06000000|native[0].row_index)
        return {"destroy_call_offset":int(sequence[14]["offset"]),"owner_read_offset":prior["owner_read_offset"],
                "delay_binary32":0,"must_defer":True}
    finally:
        md.close()
