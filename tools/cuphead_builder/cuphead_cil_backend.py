#!/usr/bin/env python3
"""Profile decoded Cuphead CIL for a native ARM11 backend.

This is an input to the compiler, not a substitute gameplay implementation.
It preserves instruction order, metadata-token symbols and branch targets.
"""
from __future__ import annotations
import argparse, collections, json, pathlib

CONTROL = {"br","br.s","brfalse","brfalse.s","brtrue","brtrue.s","beq","beq.s","bne.un","bne.un.s","bge","bge.s","bgt","bgt.s","ble","ble.s","blt","blt.s","switch","leave","leave.s"}
ARITH = {"add","add.ovf","add.ovf.un","sub","sub.ovf","sub.ovf.un","mul","mul.ovf","mul.ovf.un","div","div.un","rem","rem.un","and","or","xor","shl","shr","shr.un","neg","not"}
MEMORY = {"ldfld","ldflda","stfld","ldsfld","ldsflda","stsfld","ldelem","ldelem.i1","ldelem.u1","ldelem.i2","ldelem.u2","ldelem.i4","ldelem.u4","ldelem.i8","ldelem.i","ldelem.r4","ldelem.r8","ldelem.ref","stelem","stelem.i","stelem.i1","stelem.i2","stelem.i4","stelem.i8","stelem.r4","stelem.r8","stelem.ref","ldobj","stobj","initobj","cpobj","newarr","ldlen"}
CALLS = {"call","callvirt","newobj","ldftn","ldvirtftn"}
BRANCH_PREFIXES = ("br","beq","bne","bge","bgt","ble","blt","switch","leave")

def classify(ins):
    op = ins.get("opcode", "")
    if op in CALLS: return "call"
    if op in CONTROL: return "control_flow"
    if op in ARITH: return "arithmetic"
    if op in MEMORY: return "memory"
    if op.startswith(("ldarg","starg","ldloc","stloc","ldc","ldind","stind","conv.")) or op in {"ldnull","dup","pop","ret","throw","rethrow","endfinally","endfilter","box","unbox","unbox.any","castclass","isinst","sizeof","ldstr","ldtoken"}: return "stack_and_types"
    if op.startswith(BRANCH_PREFIXES): return "control_flow"
    return "requires_backend_review"

def is_simple_accessor(method):
    ins = method.get("instructions", [])
    ops = [x.get("opcode") for x in ins]
    if ops == ["ldarg.0", "ldfld", "ret"] or ops == ["ldsfld", "ret"]:
        return "field_getter"
    if ops in (["ldarg.0", "ldarg.1", "stfld", "ret"], ["ldarg.0", "stsfld", "ret"]):
        return "field_setter"
    if ops == ["ldarg.0", "ldarg.s", "stfld", "ret"]:
        if ins[1].get("operand") in (1, "argument(0x0001)"):
            return "field_setter"
    return None

def analyze(path):
    opcodes=collections.Counter(); categories=collections.Counter(); symbols=collections.Counter()
    assemblies=collections.Counter(); classes=collections.Counter(); statuses=collections.Counter()
    accessor=collections.Counter(); samples=collections.defaultdict(list); unresolved=[]
    method_count=0; decoded=0; game_methods=0; game_decoded=0
    with pathlib.Path(path).open(encoding="utf-8") as stream:
        for line_no,line in enumerate(stream,1):
            if not line.strip(): continue
            try: m=json.loads(line)
            except ValueError:
                unresolved.append({"line":line_no,"reason":"invalid_json"}); continue
            method_count+=1; asm=m.get("assembly",""); cls=m.get("type",""); name=m.get("name","")
            assemblies[asm]+=1; classes[asm]+=1
            status=m.get("body_status","unknown"); statuses[status]+=1
            if asm=="Assembly-CSharp.dll":
                game_methods+=1
            if status!="decoded":
                continue
            decoded+=1
            if asm=="Assembly-CSharp.dll": game_decoded+=1
            instructions=m.get("instructions") or []
            kind=is_simple_accessor(m)
            if kind:
                accessor[kind]+=1
                if len(samples[kind])<30: samples[kind].append({"class":cls,"method":name,"signature_hex":m.get("signature_hex"),"instructions":instructions})
            for ins in instructions:
                op=ins.get("opcode","<missing>")
                opcodes[op]+=1; categories[classify(ins)]+=1
                if op in CALLS:
                    operand=ins.get("operand") or {}
                    sym=operand.get("symbol")
                    if sym: symbols[sym]+=1
                    else: unresolved.append({"class":cls,"method":name,"offset":ins.get("offset"),"opcode":op,"token":operand})
    return {
      "schema":1,"backend_target":"ARM11 little-endian; native code generation pending",
      "source":{"method_records":method_count,"decoded_method_bodies":decoded,"game_assembly_methods":game_methods,"game_assembly_decoded":game_decoded},
      "body_status_counts":dict(statuses.most_common()),
      "instruction_count":sum(opcodes.values()),
      "distinct_opcodes":len(opcodes),
      "opcode_counts":dict(opcodes.most_common()),
      "instruction_category_counts":dict(categories.most_common()),
      "simple_accessor_counts":dict(accessor.most_common()),
      "simple_accessor_samples":dict(samples),
      "external_and_internal_call_targets":dict(symbols.most_common()),
      "unresolved_call_tokens":unresolved[:1000],
      "top_call_targets":[list(item) for item in symbols.most_common(200)],
      "backend_notes":[
        "The CIL dump contains decoded instructions and symbolic metadata tokens, not a runnable CLR runtime.",
        "Method bodies with exception handlers, generics, virtual dispatch, delegates, iterators and managed object semantics require explicit runtime support.",
        "UnityEngine and Rewired calls must be routed to native compatibility services; unknown calls must fail closed rather than silently no-op.",
        "Simple field accessors are identified as a low-risk first AOT tranche, but need field layout and signature metadata before native emission."
      ]
    }

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("methods_jsonl")
    ap.add_argument("--output",required=True)
    args=ap.parse_args()
    report=analyze(args.methods_jsonl)
    out=pathlib.Path(args.output); out.mkdir(parents=True,exist_ok=True)
    (out/"CUPHEAD-CIL-ARM11-BACKEND-PLAN.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    lines=["# Cuphead CIL → ARM11 backend profile","",f"- Method records: **{report['source']['method_records']:,}**",f"- Decoded bodies: **{report['source']['decoded_method_bodies']:,}**",f"- Cuphead game methods decoded: **{report['source']['game_assembly_decoded']:,}**",f"- Instructions: **{report['instruction_count']:,}**",f"- Distinct opcodes: **{report['distinct_opcodes']}**","","## First AOT tranche","", "| Accessor form | Count |","|---|---:|"]
    for k,v in report["simple_accessor_counts"].items(): lines.append(f"| {k} | {v:,} |")
    lines += ["","## Instruction categories","","| Category | Instructions |","|---|---:|"]
    for k,v in report["instruction_category_counts"].items(): lines.append(f"| {k} | {v:,} |")
    lines += ["","## Highest-frequency calls","","| Target | Calls |","|---|---:|"]
    for k,v in report["top_call_targets"][:50]: lines.append(f"| `{k}` | {v:,} |")
    lines += ["","## Backend constraints",""]+["- "+x for x in report["backend_notes"]]
    (out/"CUPHEAD-CIL-ARM11-BACKEND-PLAN.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(json.dumps({k:report[k] for k in ("source","instruction_count","distinct_opcodes","simple_accessor_counts","instruction_category_counts")},indent=2))
if __name__=="__main__": main()
