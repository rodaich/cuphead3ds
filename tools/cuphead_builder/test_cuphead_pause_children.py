"""Compile and execute the original PauseManager .cctor/AddChild/Reset route."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
from unittest import TestCase, skipUnless
from unittest.mock import patch
from types import SimpleNamespace as Row

try:
    from . import cuphead_arm11_aot as aot, cuphead_pause_children_proof as p, cuphead_pause_state_proof as pause
    from . import test_cuphead_fixed_time as arm, test_cuphead_plane_player_startdead as shared
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_arm11_aot as aot
    import cuphead_pause_children_proof as p
    import cuphead_pause_state_proof as pause
    import test_cuphead_fixed_time as arm
    import test_cuphead_plane_player_startdead as shared
    from cuphead_collision_layout import Metadata


class PauseChildrenTests(TestCase):
    def test_pause_list_canonical_base_and_timing_not_derived_from_name(self):
        def typ(ns,name,**kwargs):
            return Row(TypeNamespace=ns,TypeName=name,**kwargs)
        def ref(table,target):
            return Row(table=Row(name=table),row=target)
        link=typ("UnityEngine","MonoBehaviour")
        root=typ("","AbstractMonoBehaviour",Extends=ref("TypeRef",link))
        pausable=typ("","AbstractPausableComponent",Flags=Row(tdAbstract=False,tdInterface=False),
                     Extends=ref("TypeDef",root))
        manager=typ("","PauseManager",Flags=Row(tdBeforeFieldInit=True))
        resolved=object()
        scope=Row(resolve_ref=lambda tables,src:("core",resolved,"UnityEngine.CoreModule"))
        with patch.object(p,"at",side_effect=lambda t,k,i:{("game",0x35c):root,("core",0x79):resolved}[t,i]):
            p.verify_pausable_scope(scope,"game",manager,pausable)
            manager.Flags.tdBeforeFieldInit=False
            with self.assertRaisesRegex(ValueError,"^pause_children_exact_type_initializer_barrier_required$"):
                p.verify_pausable_scope(scope,"game",manager,pausable)
            manager.Flags.tdBeforeFieldInit=True
            pausable.Extends.row=typ("","AbstractMonoBehaviour")
            with self.assertRaisesRegex(ValueError,"^pause_children_pausable_inheritance_scope_changed$"):
                p.verify_pausable_scope(scope,"game",manager,pausable)

    @skipUnless(shared.audit(),"requires authorized original audit")
    def test_authored_constructor_and_add_use_the_same_real_closed_list(self):
        game=aot.read_methods(shared.audit(),p.GAME)
        methods={t:dict(game[t]) for t in (p.CCTOR,p.ADD,pause.RESET)}
        methods[0x060012c4]={}
        for t in (p.CCTOR,p.ADD):
            p.verify_children_body(shared.raw(methods[t]["instructions"]),t)
        parent=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,call_offset=1)
        parent["pause_state"]=dict(field=pause.FIELD,owner=pause.OWNER,enum=pause.ENUM,values=(0,1),cctor=pause.CCTOR,
            reads=pause.READS,writes=pause.WRITES,requires_real_cctor=True,covers_cross_assembly_writes=False,
            covers_unpause_execution=False)
        def compile():
            return aot.emit_c(methods,[p.CCTOR,p.ADD,pause.RESET],player_find_proof=parent,unity_registry=True,
                arena_ref_writes=True,enum32={"0x020009cb":"08"},ref_types={
                    "0x020009c8":"AbstractPausableComponent","0x020009d2":"AbstractPlayerController",
                    "0x02000a1d":"LevelPlayerController"},base_prefixes={
                    "0x02000a1d":"0x020009d2","0x020009d2":"0x020009c8"})
        with self.assertRaisesRegex(aot.Unsupported,"IL_210b5c newobj"):
            compile()
        pr=dict(class_=p.OWNER,base=p.BASE,field=p.FIELD,closed=p.SPEC,cctor=p.CCTOR,add=p.ADD,
            body_sha=(p.CTOR_SHA,p.ADD_SHA),sites=(p.CTOR_SITE,p.PUBLISH_SITE,p.READ_SITE,p.ADD_SITE),
            beforefieldinit=True,covers_remove_or_event_dispatch=False)
        pr["class"]=pr.pop("class_")
        parent["pause_children"]=pr
        code=compile()
        self.assertIn("cup_u_pause_children_append(arg0,cup_match_020009c8)",code)
        self.assertIn("cup_aot_06003aed(); if (!cup_u_pause_state_write(",code)
        pr["closed"]="1512050112a724"
        with self.assertRaisesRegex(aot.Unsupported,"closed children receipt"):
            compile()
        if os.getenv("ARM11_CC"):
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                obj,elf,ld=(root/name for name in ("pause.o","pause.elf","entry.ld"))
                cc=shlex.split(os.environ["ARM11_CC"])
                aot.compile_object(code,obj,cc)
                ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
                native=Path(__file__).with_name("native")
                subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                    "-nostdlib","-std=c11","-O2","-Wall","-Wextra","-Werror",f"-Wl,-e,main,-T,{ld}",
                    *[str(native/name) for name in ("cuphead_pause_children_test.c","cuphead_pause_children.c",
                                                   "cuphead_pause_state.c","cuphead_object_arena.c")],
                    str(obj),"-o",str(elf)],check=True)
                arm.FixedTimeTests.run_elf(self,elf,instruction_budget=150000)

    @skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and shared.audit(),"requires original linked DLLs")
    def test_exact_linked_clr_list_constructor_and_ordered_addchild(self):
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            out=p.prove_pause_children(md,aot.read_methods(shared.audit(),p.GAME),aot.read_methods(shared.audit(),p.CLR))
        finally:
            md.close()
        self.assertEqual(out["closed"],p.SPEC)
        self.assertEqual(out["sites"],(p.CTOR_SITE,p.PUBLISH_SITE,p.READ_SITE,p.ADD_SITE))
        self.assertFalse(out["covers_remove_or_event_dispatch"])
