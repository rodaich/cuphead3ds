"""Verify original float flow and use a controlled out-word provider."""
import ctypes as c
import os
from types import SimpleNamespace
from pathlib import Path
import unittest

from tools.cuphead_builder import cuphead_dialoguer_float_projection as p


def archive():
    if os.getenv("CUPHEAD_PRIVATE_AUDIT"):
        return Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
    if os.getenv("CUPHEAD_LOCAL_ARCHIVE"):
        return Path(os.environ["CUPHEAD_LOCAL_ARCHIVE"])/"methods.jsonl"
    return None


class DialoguerFloatProjectionTests(unittest.TestCase):
    def test_preserves_utf16_order_and_output_on_parse_failure(self):
        rows=[{"id":5,"name":"ignored","variable":"-0"}, {"id":1,"name":"ignored 2","variable":"未"}]
        data={"globals":{"booleans":{"variables":[]},"floats":{"variables":rows},"strings":{"variables":[]}},
              "dialogues":[],"themes":{"themes":[]}}
        seen=[]
        def parse(raw):
            seen.append(raw)
            return (True,0x80000000) if len(seen)==1 else (False,0)
        self.assertEqual(p.project_float_words(data,parse),(0x80000000,0))
        self.assertEqual(seen,[r["variable"].encode("utf-16le") for r in rows])
        with self.assertRaisesRegex(p.DialoguerFloatError,"mono_result_unverified"):
            p.project_float_words(data,lambda _:(False,True))
        with self.assertRaisesRegex(p.DialoguerFloatError,"provider_required"):
            p.project_float_words(data,None)

    @unittest.skipUnless(archive(),"requires authorized original CIL audit")
    def test_exact_original_branch_targets_following_instruction(self):
        nodes=p.read_methods(archive(),p.GAME)[p.ROOT]["instructions"]
        p.verify_original_float_flow(nodes)
        change=[dict(node) for node in nodes]
        change[49]["operand"]+=1
        with self.assertRaisesRegex(p.DialoguerFloatError,"original_flow_unverified"):
            p.verify_original_float_flow(change)

    @unittest.skipUnless(archive() and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "requires exact linked original game and Mono DLLs")
    def test_linked_float_try_parse_original_proof(self):
        md=p.Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            p.prove_original_float_prefix(md,p.read_methods(archive(),p.GAME),p.read_methods(archive(),p.CLR))
        finally:
            md.close()

    def test_mono_leaf_binds_exact_utf16_out_and_releases_pin(self):
        box=c.c_uint8(1)
        values=[]
        freed=[]
        def get_method(image,token,ctx):
            self.assertEqual((image,token,ctx),(81,0x0600029a,None))
            return 9
        def new_string(domain,words,size):
            self.assertEqual(domain,17)
            values.append(tuple(words[:size]))
            return 21
        def invoke(target,receiver,args,error):
            self.assertEqual((target,receiver,args[0]),(9,None,21))
            c.c_uint32.from_address(args[1]).value=0x80000000
            return 31
        api=SimpleNamespace(mono_get_method=get_method,mono_string_new_utf16=new_string,
            mono_runtime_invoke=invoke,mono_class_get=lambda image,token:token,
            mono_object_get_class=lambda obj:0x02000022,mono_object_unbox=lambda obj:c.addressof(box),
            mono_gchandle_new=lambda obj,pinned:4,mono_gchandle_get_target=lambda pin:21,
            mono_gchandle_free=freed.append)
        provider=p.BundledMonoFloatParser(api,81,17)
        self.assertEqual(provider("A🌟".encode("utf-16le")),(True,0x80000000))
        self.assertEqual(values,[(0x41,0xd83c,0xdf1f)])
        api.mono_object_get_class=lambda obj:0
        with self.assertRaisesRegex(p.DialoguerFloatError,"mono_invoke_unverified"):
            provider(b"")
        self.assertEqual(freed,[4,4])

    @unittest.skipUnless(os.name=="nt" and archive() and os.getenv("CUPHEAD_ORIGINAL_INSTALL_ROOT"),
                         "requires initialized Windows access to bundled original Mono")
    def test_bundled_mono_provider_invokes_the_exact_signed_leaf(self):
        from tools.cuphead_builder.cuphead_levels_mono_runtime_probe import inputs, run_child
        root=Path(os.environ["CUPHEAD_ORIGINAL_INSTALL_ROOT"])
        _,game,_=inputs(root)
        md=p.Metadata(game)
        try:
            p.prove_original_float_prefix(md,p.read_methods(archive(),p.GAME),p.read_methods(archive(),p.CLR))
        finally:
            md.close()
        def observe(api,corlib,domain):
            parse=p.BundledMonoFloatParser(api,corlib,domain)
            return tuple(parse(x.encode("utf-16le")) for x in ("37","","not-numeric"))
        self.assertEqual(run_child(root,"v2.0.50727",scoped_observer=observe),
                         ((True,0x42140000),(False,0),(False,0)))
