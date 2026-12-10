"""Authenticate the exact original OnGrounded platform dispatch slot, fail closed."""
try:
    from .cuphead_collision_layout import (Metadata, rows, blob, table_name, type_name,
                                           CilMethodBody, _DnfileMethodBodyReader)
except ImportError:
    from cuphead_collision_layout import (Metadata, rows, blob, table_name, type_name,
                                          CilMethodBody, _DnfileMethodBodyReader)

OWNER = 0x0200043C
DECLARATION = 0x06000FF2
GROUNDED = 0x06003DB0
MOTOR = 0x02000A1F
OFFSET = 0x21E5D0
SIGNATURE = bytes.fromhex("200101120d")


class PlatformSlotError(ValueError):
    """Cannot authenticate the exact original virtual slot."""


def need(condition, reason):
    if not condition:
        raise PlatformSlotError(reason)


def row_at(items, rid, reason):
    need(type(rid) is int and 0 < rid <= len(items) and items[rid - 1] is not None, reason)
    return items[rid - 1]


def prove_slot_tables(tables):
    types, methods, refs, assemblies = (rows(tables, x) for x in
                                        ("TypeDef", "MethodDef", "TypeRef", "Assembly"))
    need(len(assemblies) == 1 and str(assemblies[0].Name) == "Assembly-CSharp",
         "expected original Assembly-CSharp metadata")
    base = row_at(types, OWNER & 0xffffff, "missing LevelPlatform TypeDef")
    declaration = row_at(methods, DECLARATION & 0xffffff, "missing AddChild declaration")
    need(type_name(base) == "LevelPlatform", "wrong LevelPlatform TypeDef")
    transform = row_at(refs, 3, "missing original Transform argument")
    scope = transform.ResolutionScope
    need(type_name(transform) == "UnityEngine.Transform" and table_name(scope) == "AssemblyRef"
         and scope.row is not None and str(scope.row.Name) == "UnityEngine.CoreModule"
         and not blob(scope.row.PublicKey), "wrong original Transform argument scope")

    type_tokens = {id(t): 0x02000000 | i for i, t in enumerate(types, 1)}
    method_tokens = {id(m): 0x06000000 | i for i, m in enumerate(methods, 1)}
    children = {}
    for t in types:
        parent = t.Extends
        if table_name(parent) == "TypeDef" and getattr(parent, "row_index", 1) != 0:
            need(id(parent.row) in type_tokens, "malformed local inheritance edge")
            children.setdefault(type_tokens[id(parent.row)], []).append(t)
    parents, seen, queue = {OWNER: None}, set(), [base]
    for t in queue:
        tok = type_tokens[id(t)]
        need(tok not in seen, "cyclic or ambiguous LevelPlatform hierarchy")
        seen.add(tok)
        for child in children.get(tok, ()):
            key = type_tokens[id(child)]
            need(key not in parents, "cyclic or ambiguous LevelPlatform hierarchy")
            parents[key] = tok
            queue.append(child)

    chosen, abstract, owners = {}, set(), {}
    for t in queue:
        tok = type_tokens[id(t)]
        candidates = []
        for link in t.MethodList:
            m = link.row
            need(id(m) in method_tokens, "unresolved LevelPlatform method owner")
            mid = method_tokens[id(m)]
            need(mid not in owners, "ambiguous LevelPlatform MethodDef ownership")
            owners[mid] = tok
            if str(m.Name) == "AddChild" and blob(m.Signature) == SIGNATURE:
                candidates.append((mid, m))
        need(len(candidates) <= 1, "duplicate exact AddChild slot signature")
        if tok == OWNER:
            need(len(candidates) == 1 and candidates[0][1] is declaration,
                 "wrong original AddChild declaration owner")
        target = chosen.get(parents[tok])
        if candidates:
            mid, m = candidates[0]
            flags = m.Flags
            need(flags.mdVirtual and not flags.mdStatic and not flags.mdFinal
                 and bool(flags.mdNewSlot) == (tok == OWNER)
                 and bool(flags.mdReuseSlot) == (tok != OWNER),
                 "unsupported AddChild declaration/hiding/final slot flags")
            if flags.mdAbstract:
                need(t.Flags.tdAbstract, "abstract AddChild on concrete type")
                target = None
            else:
                need(int(m.Rva) > 0 and m.ImplFlags.miIL and m.ImplFlags.miManaged
                     and not m.ImplFlags.miInternalCall, "AddChild slot body is not original managed IL")
                target = mid
        chosen[tok] = target
        if t.Flags.tdAbstract:
            abstract.add(tok)
        else:
            need(target is not None, "concrete receiver has no supported AddChild slot")

    # Refuse explicit redirects relevant to this slot; resolve both definition and
    # MemberRef names rather than mistaking an unrelated explicit interface method
    # for an AddChild override. A valid explicit target is not yet dispatched here.
    slot_methods = {t for t in chosen.values() if t is not None} | {DECLARATION}
    for impl in rows(tables, "MethodImpl"):
        owner = getattr(getattr(impl, "Class", None), "row", None)
        need(id(owner) in type_tokens, "unresolved MethodImpl class")
        if type_tokens[id(owner)] not in seen:
            continue
        for link in (impl.MethodDeclaration, impl.MethodBody):
            m = getattr(link, "row", None)
            need(m is not None and table_name(link) in ("MethodDef", "MemberRef"),
                 "unresolved MethodImpl target on LevelPlatform hierarchy")
            need(method_tokens.get(id(m)) not in slot_methods
                 and not (str(m.Name) == "AddChild" and blob(m.Signature) == SIGNATURE),
                 "explicit MethodImpl on AddChild slot is unsupported")

    return {
        "declaration": DECLARATION,
        "targets": {tok: mid for tok, mid in chosen.items() if tok not in abstract},
        "abstract_receiver_types": tuple(sorted(abstract)),
    }


def prove_original_platform_addchild(original_path, grounded_record):
    """Check untouched raw OnGrounded bytes and derive its exact receiver dispatch."""
    r = grounded_record
    need(isinstance(r, dict) and r.get("assembly") == "Assembly-CSharp.dll"
         and r.get("metadata_token") == f"0x{GROUNDED:08x}"
         and r.get("declaring_type_token") == f"0x{MOTOR:08x}" and r.get("type") == "LevelPlayerMotor"
         and r.get("name") == "OnGrounded" and r.get("signature_hex") == "200001"
         and r.get("body_status") == "decoded" and r.get("exception_handlers") == []
         and r.get("local_signature_hex") == "07011290f0", "expected untouched original OnGrounded audit")
    md = Metadata(original_path)
    try:
        tables = md.game.net.mdtables
        motor = row_at(rows(tables, "TypeDef"), MOTOR & 0xffffff, "missing original motor")
        source = row_at(rows(tables, "MethodDef"), GROUNDED & 0xffffff, "missing original OnGrounded")
        need(type_name(motor) == "LevelPlayerMotor" and any(i.row is source for i in motor.MethodList)
             and str(source.Name) == "OnGrounded" and blob(source.Signature) == b"\x20\x00\x01"
             and int(source.Rva) == r.get("rva"), "raw OnGrounded method does not match audit")
        body = CilMethodBody(_DnfileMethodBodyReader(md.game, source))
        slot = body.local_var_sig_tok
        need(not body.exception_handlers and slot is not None and slot.table == 0x11
             and blob(row_at(rows(tables, "StandAloneSig"), slot.rid,
                             "missing raw OnGrounded local signature").Signature).hex()
             == r["local_signature_hex"], "raw original OnGrounded locals differ")
        raw, decoded = body.instructions, r.get("instructions") or []
        need(len(raw) == len(decoded) and all(int(i.offset) == a.get("offset")
             and str(i.opcode.name) == a.get("opcode") and bytes(i.get_bytes()).hex() == a.get("bytes")
             for i, a in zip(raw, decoded)), "raw original OnGrounded instructions differ")
        sites = [i for i, n in enumerate(raw) if n.opcode.name == "callvirt"
                 and getattr(n.operand, "value", None) == DECLARATION]
        need(len(sites) == 1 and int(raw[sites[0]].offset) == OFFSET,
             "raw original AddChild callvirt is not the unique supported site")
        op = decoded[sites[0]].get("operand")
        need(isinstance(op, dict) and op.get("table") == "MethodDef"
             and op.get("rid") == DECLARATION & 0xffffff and op.get("symbol") == "LevelPlatform::AddChild",
             "decoded AddChild operand disagrees with the authenticated slot")
        return dict(prove_slot_tables(tables), offset=OFFSET)
    finally:
        md.close()
