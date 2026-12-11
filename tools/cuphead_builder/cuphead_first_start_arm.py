"""Lower the bounded entry of the original startup iterator.

Unlowered states are delegated to the full original MoveNext at its entry
with an unchanged receiver. This fragment is not a stand-alone game boot.
"""
from .cuphead_first_awake_proof import need
from .cuphead_first_start_proof import CAPTURE, ITERATOR_TAG, MOVE, verify_archive

CURRENT,DISPOSING,PC="0x04006058","0x04006059","0x0400605a"


def _flow(methods):
    verify_archive(methods)
    instructions=methods[MOVE]["instructions"]
    base=0x8cab8
    code=bytes.fromhex("".join(i["bytes"] for i in instructions))
    def branch(at,width,opcode):
        off=at-base
        need(code[off]==opcode,"first_start_bad_branch")
        return at+1+width+int.from_bytes(code[off+1:off+1+width],"little",signed=True)
    switch=0x8cac7-base
    n=int.from_bytes(code[switch+1:switch+5],"little")
    end=0x8cac7+5+4*n
    heads=[end+int.from_bytes(code[switch+5+4*i:switch+9+4*i],"little",signed=True)
           for i in range(n)]
    false_epilogue=branch(end,4,0x38)
    true_epilogue=branch(heads[0]+22,4,0x38)
    need(code[:switch+1]==bytes.fromhex("027b5a6000040a02157d5a6000040645") and
         n==20 and heads[:3]==[0x8cb21,0x8cb3c,0x8cb57] and
         code[false_epilogue-base:true_epilogue-base+2]==b"\x16\x2a\x17\x2a",
         "first_start_bad_dispatch")
    for i,head in enumerate(heads[:2]):
        off=head-base
        need(code[off:off+7]==b"\x02\x14\x7d\x58\x60\x00\x04" and
             code[off+7:off+13]==b"\x02\x7b\x59\x60\x00\x04" and
             branch(head+13,1,0x2d)==head+22 and
             code[off+15:off+22]==bytes([2,0x17+i,0x7d,0x5a,0x60,0,4]) and
             branch(head+22,4,0x38)==true_epilogue,"first_start_bad_yield")
    return n


def emit_move_entry(methods,fields,sizes):
    n=_flow(methods)
    total=sizes.get(ITERATOR_TAG)
    expected={CAPTURE:("06128fb8",76),CURRENT:("061c",80),DISPOSING:("0602",84),PC:("0608",88)}
    need(total==92 and all(
        fields.get(tok,{}).get("owner_token")==ITERATOR_TAG and
        fields[tok].get("signature_hex")==sig and fields[tok].get("offset")==offset and
        fields[tok].get("object_size")==total for tok,(sig,offset) in expected.items()),
        "first_start_bad_move_layout")
    pc,cur,disposing=(expected[key][1] for key in (PC,CURRENT,DISPOSING))
    return f'''
#include "cuphead_first_start.h"
#include "cuphead_object_arena.h"

extern unsigned char *cup_aot_06000d9d(unsigned char *);

/* Original scene callback: call start_cr, invoke StartCoroutine on this
 * receiver synchronously, and pop its handle. This entry is valid only for
 * this exact Start body, which does not inspect or retain the handle. */
CupFirstStartStep cup_aot_06000d9c(CupFirstStart *scheduler,uint32_t frame,
                                  unsigned char *receiver,CupFirstStartContinuation *next)
{{
    if (!cup_first_start_ready(scheduler,frame,receiver))
        return CUP_FIRST_START_REJECT;
    unsigned char *iterator=cup_aot_06000d9d(receiver);
    if (!cup_rt_matches_payload(iterator,CUP_FIRST_START_ITERATOR,{total}u))
        return CUP_FIRST_START_FAIL;
    return cup_first_start(scheduler,frame,receiver,iterator,cup_first_start_move_entry,next);
}}

static uint32_t read_word(const unsigned char *p)
{{
    return (uint32_t)p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}}

static void write_word(unsigned char *p,uint32_t value)
{{
    for (unsigned j=0;j<4;j++) p[j]=(unsigned char)(value>>(j*8));
}}

int cup_first_start_move_entry(void *opaque, unsigned char *iterator, uint32_t *more,
                               unsigned char **current)
{{
    if (!more || !current || !cup_rt_matches_payload(iterator,CUP_FIRST_START_ITERATOR,{total}u))
        return 0;
    unsigned char *pc=iterator+{pc};
    const uint32_t before=read_word(pc);
    if (before>=2u && before<{n}u) {{
        /* Preserve entry state for the real full method, not a scene jump. */
        const CupFirstStartContinuation *next=opaque;
        return next && next->move ? next->move(next->context,iterator,more,current) : 0;
    }}
    write_word(pc,UINT32_MAX);
    if (before>=2u) {{
        *more=0u;
        return 1;
    }}
    write_word(iterator+{cur},0u);
    if (!iterator[{disposing}]) write_word(pc,before+1u);
    *current=0;
    *more=1u;
    return 1;
}}
'''
