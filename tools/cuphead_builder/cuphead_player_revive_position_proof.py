"""Link the two original revive root-position calls without replacing the callbacks."""
from hashlib import sha256

try:
    from .cuphead_player_spawn_position_proof import prove_core_position_setter, setter_operand
    from .cuphead_player_revive_slots_proof import CONTROLLER, PRE, REVIVE, SIG
    from .cuphead_transform_list_proof import exact_body
except ImportError:
    from cuphead_player_spawn_position_proof import prove_core_position_setter, setter_operand
    from cuphead_player_revive_slots_proof import CONTROLLER, PRE, REVIVE, SIG
    from cuphead_transform_list_proof import exact_body


CALLS={
    PRE:("OnPreRevive",0x21226c,"06f0756358ede20b8ddbe0ff8f55c7cca18ad89243df34d92c8e2fa2a64c36b6"),
    REVIVE:("OnRevive",0x212343,"c5c795f2193c7eb389f0b05989e6a166be40cad6364819151674b2117fbcd658"),
}


def check_tail(raw,site,pin):
    if (sha256(b"".join(i.get_bytes() for i in raw)).hexdigest()!=pin or
        tuple((i.opcode.name,getattr(i.operand,"value",None)) for i in raw[-5:])!=(
           ("ldarg.0",None),("call",0x06000956),("ldarg.1",None),("callvirt",0x0a00017c),("ret",None))
        or raw[-2].offset!=site):
        raise ValueError("revive_position_original_position_flow_unverified")


def prove_player_revive_position(md,game,core):
    for method,(name,site,pin) in CALLS.items():
        raw,decoded=exact_body(md.game,game,CONTROLLER&0xffffff,method&0xffffff,name,SIG)
        check_tail(raw,site,pin)
        if not setter_operand(decoded[-2].get("operand")):
            raise ValueError("revive_position_original_scope_unverified")
    return {**prove_core_position_setter(md,md.game.net.mdtables,core),
            "sites":{m:r[1] for m,r in CALLS.items()},"covers_live_physics":False}
