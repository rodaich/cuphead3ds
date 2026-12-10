"""Prove where the original raycast debug line crosses Unity's internal ABI."""
try:
    from .cuphead_collision_layout import Metadata, blob, rows, table_name, type_name
    from .cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
except ImportError:
    from cuphead_collision_layout import Metadata, blob, rows, table_name, type_name
    from cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader

GAME="Assembly-CSharp.dll"
WRAPPER=0x06000f3a
MEMBER=0x0a0006b2
CORE=0x0600040b
CALL=0x0600040d
PUBLIC_SIG="000301112111211165"
CORE_SIG="0003011181c01181c0118488"
NATIVE_SIG="000501101181c0101181c0101184880c02"
PROOF=(WRAPPER,MEMBER,CORE,CALL,0,1)


def need(ok):
    if not ok:
        raise ValueError("original_debug_drawline_unverified")


def exact_record(row):
    need((row.get("assembly"),row.get("type"),row.get("declaring_type_token"),row.get("name"),
          row.get("signature_hex"),row.get("is_static"),row.get("exception_handlers"))
         ==(GAME,"Debug","0x0200041f","DrawLine",PUBLIC_SIG,True,[]))
    ops=row.get("instructions",[])
    need([x.get("opcode") for x in ops]==["ldarg.0","ldarg.1","ldarg.2","call","ret"])
    d=ops[3].get("operand",{})
    need((d.get("table"),d.get("rid"),d.get("symbol"),d.get("scope_assembly"),d.get("scope_public_key_token"),
          d.get("signature_hex"))==("MemberRef",MEMBER&0xffffff,"UnityEngine.Debug::DrawLine",
                                     "UnityEngine.CoreModule","",PUBLIC_SIG))
    return ops


def prove_debug_draw_line(path, wrapper):
    """Return only the audited internal crossing and literal defaults."""
    canonical=exact_record(wrapper)
    md=Metadata(path)
    try:
        game=md.game.net.mdtables
        def defn(pe,t,token,owner_type,name,sig):
            method_list=rows(t,"MethodDef")
            rid=token&0xffffff
            need(0<rid<=len(method_list))
            m=method_list[rid-1]
            need(m.Flags.mdStatic and str(m.Name)==name and blob(m.Signature).hex()==sig
                 and any(e.row is m for e in owner_type.MethodList))
            return m
        cls=rows(game,"TypeDef")[0x41f-1]
        need(type_name(cls)=="Debug")
        m=defn(md.game,game,WRAPPER,cls,"DrawLine",PUBLIC_SIG)
        body=CilMethodBody(_DnfileMethodBodyReader(md.game,m))
        need(not body.exception_handlers and not body.local_var_sig_tok
             and len(body.instructions)==len(canonical)
             and all(op.offset==r["offset"] and op.get_bytes().hex()==r["bytes"]
                     and op.opcode.name==r["opcode"] for op,r in zip(body.instructions,canonical))
             and body.instructions[3].operand.value==MEMBER)
        member=rows(game,"MemberRef")[(MEMBER&0xffffff)-1]
        scope=member.Class.row.ResolutionScope
        need(str(member.Name)=="DrawLine" and blob(member.Signature).hex()==PUBLIC_SIG
             and table_name(member.Class)=="TypeRef" and type_name(member.Class.row)=="UnityEngine.Debug"
             and table_name(scope)=="AssemblyRef" and not blob(scope.row.PublicKey))
        engine, debug, module=md.resolve_ref(game,member.Class.row)
        need(module=="UnityEngine.CoreModule" and rows(engine,"TypeDef")[0x36-1] is debug)
        core_file=md.load(md.directory/(module+".dll"))
        public=defn(core_file,engine,CORE,debug,"DrawLine",CORE_SIG)
        native=defn(core_file,engine,CALL,debug,"INTERNAL_CALL_DrawLine",NATIVE_SIG)
        need(int(public.Rva)>0 and not public.ImplFlags.miInternalCall
             and int(native.Rva)==0 and native.ImplFlags.miInternalCall)
        adapter=CilMethodBody(_DnfileMethodBodyReader(core_file,public))
        instr=adapter.instructions
        need(not adapter.exception_handlers and [r.opcode.name for r in instr]==[
            "nop","ldc.i4.1","stloc.0","ldc.r4","stloc.1","ldarga.s","ldarga.s",
            "ldarga.s","ldloc.1","ldloc.0","call","ret"])
        need(instr[3].get_bytes().hex()=="2200000000"
             and [r.get_bytes().hex() for r in instr[5:8]]==["0f00","0f01","0f02"]
             and instr[10].operand.value==CALL and adapter.local_var_sig_tok is not None)
        local=rows(engine,"StandAloneSig")[adapter.local_var_sig_tok.rid-1]
        need(blob(local.Signature).hex()=="0702020c")
        return PROOF
    finally:
        md.close()
