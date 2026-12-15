"""Evaluate the original opening vertex IR on the exact privately captured draw."""
from argparse import ArgumentParser
import json
from pathlib import Path

from .cuphead_opening_fragment_c import live_indices, output_indices, varying_words
from .cuphead_opening_trace import REPORT_MAX, need
from .cuphead_opening_trace_ia_words import load
from .cuphead_opening_vertex_cpu import vertex_roots
from .cuphead_opening_vertex_ir import evaluate_words, from_bits


def restore_plan(plan):
    # JSON object keys, unlike instruction operands, are serialized as strings.
    return dict(plan, input_modes={int(k): v for k,v in plan["input_modes"].items()},
                outputs={int(k): dict(v, lanes={int(i): n for i,n in v["lanes"].items()})
                         for k,v in plan["outputs"].items()})


def words(rows, size):
    result={}
    for key,word in rows:
        key=tuple(key)
        need(len(key)==size and all(type(x) is int and x>=0 for x in key) and key not in result)
        need(type(word) is int and 0<=word<=0xffffffff)
        result[key]=word
    return result


def replay(index,binding,ia,cb):
    identity=tuple(binding[k] for k in ("draw_call","shader_pass"))
    draw,p=identity
    need(type(draw) is int and draw>0 and type(p) is int and 0<=p<3)
    need(index["schema"]=="cuphead-opening-dxbc-v3" and
         all(tuple(x[k] for k in ("draw_call","shader_pass"))==identity for x in (ia,cb)))
    variant,=index["passes"][p]["progVertex"]
    vertex,=index["vertex_plans"][p]
    pixel,=index["pixel_plans"][p]
    need(vertex["phase"] is None and pixel["phase"] is None and vertex["entry"]==variant["entry_index"])
    vs,ps=restore_plan(vertex["plan"]),restore_plan(pixel["plan"])
    roots=vertex_roots(vs,ps,variant,index["io_links"][p])
    live=live_indices(vs,roots)
    lanes=[(r,l) for r,_,l in varying_words(vs,live)]
    vs_constants=words((((w["slot"],w["vector"],w["lane"]),w["word"]) for w in cb["words"] if w["stage"]=="VS"),3)
    ps_constants=words((((w["slot"],w["vector"],w["lane"]),w["word"]) for w in cb["words"] if w["stage"]=="PS"),3)
    need(all(w["stage"] in ("VS","PS") for w in cb["words"]))
    constant_keys=lambda plan,nodes: sorted({tuple(op[1:]) for i,op in enumerate(plan["nodes"])
                                            if i in nodes and op[0]=="constant"})
    needed_vs=constant_keys(vs,live)
    needed_ps=constant_keys(ps,live_indices(ps,output_indices(ps)))
    need(set(needed_vs)<=vs_constants.keys() and set(needed_ps)==ps_constants.keys())
    constants={}
    for s,v,l in needed_vs:
        constants.setdefault(s,{}).setdefault(v,{})[l]=from_bits(vs_constants[s,v,l])
    packet=ia["input"]
    indices=packet["triangle_indices"]
    need(4<=len(packet["vertex_words"])<=6 and len(indices)==6 and
         all(type(i) is int for i in indices) and set(indices)==set(range(len(packet["vertex_words"]))))
    packed,outputs=[],[]
    for row in packet["vertex_words"]:
        inputs={}
        raw=words(zip(packet["lanes"],row,strict=True),2)
        need(set(lanes)<=raw.keys())
        for r,l in lanes:
            inputs.setdefault(r,{})[l]=from_bits(raw[r,l])
        data=evaluate_words(vs,inputs,constants,live=live)
        packed.append([raw[k] for k in lanes])
        outputs.append([data[i] for i in roots])
    return dict(draw_call=draw,shader_pass=p,vertices=packed,outputs=outputs,triangles=indices,
                vs_words=[vs_constants[k] for k in needed_vs],ps_words=[ps_constants[k] for k in needed_ps])


def fullscreen_quad(outputs,triangles):
    masks=[0,0]
    corners={}
    common=None
    for i,j in enumerate(triangles):
        row=outputs[j]
        x,y,z,w=map(from_bits,row[:4])
        if not (w>0 and (common is None or common==row[3]) and 0<=z<=w and
                (x==w or x==-w) and (y==w or y==-w)):
            return False
        corner=int(x==w)|int(y==-w)<<1
        bit=1<<corner
        if masks[i//3]&bit or (corner in corners and corners[corner]!=row[2:]):
            return False
        common=row[3]
        masks[i//3]|=bit
        corners[corner]=row[2:]
    return sorted(masks) in ([7,14],[11,13])


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("index",type=Path)
    args=parser.parse_args()
    phase="inputs"
    try:
        root=args.root.resolve(strict=True)
        index=load(args.index,REPORT_MAX)
        binding=load(root/"opening-draw-binding.private.json",4096)
        ia=load(root/"opening-ia-words.private.json",65536)
        cb=load(root/"opening-constant-buffers-private"/"constants.private.json",65536)
        phase="vertex_reference"
        result=replay(index,binding,ia,cb)
        phase="fullscreen_test"
        quad=fullscreen_quad(result["outputs"],result["triangles"])
        phase="private_output"
        with (root/"opening-vertex-replay.private.json").open("x",encoding="utf-8") as f:
            json.dump(result,f,allow_nan=False)
    except (OSError,ValueError,TypeError,IndexError,KeyError):
        print(f"Original Windows DXGI opening vertex replay: phase={phase}_unverified azahar=false")
        return 1
    print(f"Original Windows DXGI opening vertex replay: phase=verified rows={len(result['outputs'])} "
          f"fullscreen_quad={str(quad).lower()} gpu_comparison=false arm11=false azahar=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
