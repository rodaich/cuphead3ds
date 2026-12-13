"""Test the strict source-layout subset without needing proprietary input."""
import copy
import hashlib
from pathlib import Path
import tempfile
from types import SimpleNamespace as Row
import unittest

from tools.cuphead_builder import cuphead_stage_managed_storage as m


def link(kind,row):
    return Row(table=Row(name=kind),row=row)


def fixture():
    def type_row(name,fields=(),parent=None):
        flags=Row(tdAbstract=False,tdInterface=False,tdAutoLayout=True,tdExplicitLayout=False,tdSequentialLayout=False)
        return Row(TypeNamespace="",TypeName=name,Flags=flags,Extends=parent,
                   FieldList=[Row(row=f) for f in fields])
    def field(name,sig):
        return Row(Name=name,Signature=sig,Flags=Row(fdStatic=False,fdHasFieldRVA=False,fdLiteral=False))
    own=(field("flag",b"\x06\x02"),field("other",b"\x06\x09"),field("scriptText",b"\x06\x0e"))
    root=Row(TypeNamespace="UnityEngine",TypeName="MonoBehaviour")
    parent=type_row("AbstractMonoBehaviour",own[:1],link("TypeRef",root))
    child=type_row("FixtureSprite",own[1:],link("TypeDef",parent))
    types=[type_row(f"Unrelated{i}") for i in range(0x35b)]+[parent,child]
    tables=Row(TypeDef=Row(rows=types),TypeRef=Row(rows=[root]),Field=Row(rows=own),
               Assembly=Row(rows=[Row(Name="Assembly-CSharp")]))
    image=b"Controlled Fixture Only"
    raw=m.RawStorage(Row(game=Row(net=Row(mdtables=tables),__data__=image)),hashlib.sha256(image).hexdigest())
    raw.scoped=lambda ref,module,n: (tables,root) if (ref is root and module=="UnityEngine.CoreModule"
                                                    and n=="UnityEngine.MonoBehaviour") else None
    fields={"0x04000001":{"owner":"AbstractMonoBehaviour","owner_token":m.BASE,"symbol":"AbstractMonoBehaviour::flag",
                        "signature_hex":"0602","offset":0,"object_size":4}}
    canon={"engine_root_payload_prefix":0,"object_sizes":{m.BASE:4},"fields":fields,"inherited_prefixes":{},"reference_slot_shapes":{}}
    return raw,canon,parent,child


class StageManagedStorageTests(unittest.TestCase):
    def test_closed_tmp_stack_records_embedded_reference_and_exact_width(self):
        from unittest.mock import patch
        raws,canon,_,child=fixture()
        field=child.FieldList[0].row
        field.Signature=bytes.fromhex("061511b250010c")
        flags=Row(tdAbstract=False,tdInterface=False,tdAutoLayout=False,
                  tdExplicitLayout=False,tdSequentialLayout=True)
        base=Row(TypeNamespace="System",TypeName="ValueType")
        raws.refs.append(base)
        raws.ref_ids[id(base)]=len(raws.refs)
        original_scoped=raws.scoped
        raws.scoped=lambda ref,module,name: ((None,base) if
            (ref,module,name)==(base,"mscorlib","System.ValueType") else
            original_scoped(ref,module,name))
        words=[Row(Name=name,Signature=bytes.fromhex(sig),Flags=field.Flags) for name,sig in
               (("itemStack","061d1300"),("index","0608"))]
        stack=Row(TypeNamespace="TMPro",TypeName="TMP_XmlTagStack`1",Flags=flags,
                  Extends=link("TypeRef",base),FieldList=[Row(row=f) for f in words])
        raws.types.extend([None]*(m.TMP_TAG_STACK-1-len(raws.types))+[stack])
        raws.type_ids[id(stack)]=m.TMP_TAG_STACK
        raws.fields=list(raws.fields)
        for f in words:
            raws.fields.append(f)
            raws.field_ids[id(f)]=len(raws.fields)
        raws.tables.GenericParam=Row(rows=[Row(Owner=Row(row=stack),Number=0)])
        raws.generic.add(id(stack))
        # The real metadata table has a row at every RID.
        for i,r in enumerate(raws.types):
            if r is None:
                raws.types[i]=Row(TypeName=f"Unused{i}",TypeNamespace="")
        with patch.object(m,"ASSET_LOADER_GAME_SHA",raws.digest):
            def build():
                return raws.build((m.ASSEMBLY,"","FixtureSprite"),(canon,))
            out=build()
            self.assertEqual(out["reference_slot_shapes"]["0x04000002"],
                             {"shape":"embedded_ref_value","raw_type_token":"0x02000c94",
                              "width":8,"embedded_offsets":[0]})
            self.assertEqual(out["fields"]["0x04000003"]["offset"],12)
            for signature,label in (
                ("061511b250020c0c","unverified_tmp_tag_stack_storage"),
                ("061511b2500109","unverified_tmp_tag_stack_storage"),
                ("061511b250010c0c","unsupported_field_storage"),
                ("061511b254010c","unsupported_generic_storage")):
                with self.subTest(signature=signature):
                    field.Signature=bytes.fromhex(signature)
                    with self.assertRaisesRegex(m.StageStorageError,label):
                        build()
            field.Signature=bytes.fromhex("061511b2500108")
            self.assertEqual(build()["reference_slot_shapes"]["0x04000002"]["width"],8)
            words[0].Signature=bytes.fromhex("0608")
            with self.assertRaisesRegex(m.StageStorageError,"unverified_tmp_tag_stack_storage"):
                build()
        with self.assertRaisesRegex(m.StageStorageError,"unverified_tmp_tag_stack_storage"):
            build()

    def test_color32_requires_exact_linked_explicit_byte_lanes(self):
        raw,_,_,_=fixture()
        ref=Row(TypeNamespace="UnityEngine",TypeName="Color32")
        base=Row(TypeNamespace="System",TypeName="ValueType")
        fields=[Row(Name=name,Signature=sig,Flags=Row(
            fdStatic=False,fdLiteral=False,fdHasFieldRVA=False))
            for name,sig in [("rgba",b"\x06\x08")]+[(n,b"\x06\x05") for n in "rgba"]]
        target=Row(Extends=link("TypeRef",base),FieldList=[Row(row=f) for f in fields],
                   Flags=Row(tdExplicitLayout=True,tdSequentialLayout=False,
                             tdAutoLayout=False,tdInterface=False))
        offsets=[Row(Field=Row(row=f),Offset=i) for i,f in zip((0,0,1,2,3),fields)]
        linked=Row(TypeRef=Row(rows=[base]),Field=Row(rows=fields),FieldLayout=Row(rows=offsets))
        def scoped(r,module,name):
            if (r,module,name)==(ref,"UnityEngine.CoreModule","UnityEngine.Color32"):
                return linked,target
            if (r,module,name)==(base,"mscorlib","System.ValueType"):
                return None,base
            self.fail("unexpected scope")
        raw.scoped=scoped
        self.assertEqual(raw.engine_color32(ref),(4,4))
        offsets[-1].Offset=4
        with self.assertRaisesRegex(m.StageStorageError,"unverified_color32_storage"):
            raw.engine_color32(ref)

    def test_bounds_proves_only_two_exact_same_image_vector3_values(self):
        raw,_,_,_=fixture()
        name="UnityEngine.Bounds"
        ref=Row(TypeNamespace="UnityEngine",TypeName="Bounds")
        base=Row(TypeNamespace="System",TypeName="ValueType")
        flags=Row(tdSequentialLayout=True,tdAutoLayout=False,
                  tdExplicitLayout=False,tdInterface=False)
        ff=Row(fdStatic=False,fdHasFieldRVA=False,fdLiteral=False)
        def make(n,items):
            return Row(TypeNamespace="UnityEngine",TypeName=n,Flags=flags,Extends=link("TypeRef",base),
                       FieldList=[Row(row=Row(Name=x,Signature=s,Flags=ff)) for x,s in items])
        v=make("Vector3",[(x,b"\x06\x0c") for x in "xyz"])
        b=make("Bounds",[(x,b"\x06\x11\x04") for x in ("m_Center","m_Extents")])
        table=Row(TypeRef=Row(rows=[base]),TypeDef=Row(rows=[v,b]),
                  Field=Row(rows=[e.row for p in (v,b) for e in p.FieldList]))
        def scoped(r,module,n):
            if (r,module,n)==(ref,"UnityEngine.CoreModule",name):
                return table,b
            if (r,module,n)==(base,"mscorlib","System.ValueType"):
                return None,base
            self.fail("unexpected type scope")
        raw.scoped=scoped
        raw.refs.append(ref)
        self.assertEqual(raw.value_shape((len(raw.refs)<<2)|1),(24,4))
        for field,wrong in ((b.FieldList[1].row,b"\x06\x11\x05"),
                            (v.FieldList[1].row,b"\x06\x08"),
                            (b.FieldList[1].row,b"\x06\x11\x04\x00")):
            sig=field.Signature
            field.Signature=wrong
            with self.assertRaisesRegex(m.StageStorageError,"unverified_engine_bounds_storage"):
                raw.linked_bounds(ref)
            field.Signature=sig
        table.ClassLayout=Row(rows=[Row(Parent=Row(row=b),PackingSize=1,ClassSize=24)])
        with self.assertRaisesRegex(m.StageStorageError,"unverified_engine_bounds_storage"):
            raw.linked_bounds(ref)

    def test_matrix_storage_checks_all_fields_in_column_order(self):
        raw,_,_,_=fixture()
        ref=Row(TypeNamespace="UnityEngine",TypeName="Matrix4x4")
        clr_assembly=Row(Name="mscorlib",Culture=None,PublicKey=m.STRONG_MONO,Flags=Row(afPublicKey=False),
                         MajorVersion=4,MinorVersion=0,BuildNumber=0,RevisionNumber=0)
        parent=Row(TypeNamespace="System",TypeName="ValueType",ResolutionScope=link("AssemblyRef",clr_assembly))
        fields=[Row(row=Row(Name=f"m{r}{c}",Signature=b"\x06\x0c",Flags=Row(fdStatic=False)))
                for c in range(4) for r in range(4)]
        target=Row(Extends=link("TypeRef",parent),FieldList=fields)
        raw.md.value_layout=lambda table,row: (64,4,(),tuple((i,4) for i in range(0,64,4)))
        def scoped(r,module,n):
            if (r,module,n)==(ref,"UnityEngine.CoreModule","UnityEngine.Matrix4x4"):
                return None,target
            if (r,module,n)==(parent,"mscorlib","System.ValueType"):
                return None,parent
            self.fail("unexpected type scope")
        raw.scoped=scoped
        raw.refs.append(ref)
        self.assertEqual(raw.value_shape((len(raw.refs)<<2)|1),(64,4))
        fields[4].row.Name,fields[1].row.Name=fields[1].row.Name,fields[4].row.Name
        with self.assertRaisesRegex(m.StageStorageError,"opaque_value_storage"):
            raw.value_shape((len(raw.refs)<<2)|1)

    def test_proved_parent_and_ordered_instance_alignment(self):
        raw,canon,_,_=fixture()
        out=raw.build((m.ASSEMBLY,"","FixtureSprite"),(canon,))
        cap=out["authoritative_component"]
        self.assertEqual(cap["instance_payload_bytes"],12)
        self.assertEqual(cap["typedef_token"],0x0200035d)
        self.assertEqual(out["fields"]["0x04000002"]["offset"],4)
        self.assertEqual(out["fields"]["0x04000003"]["offset"],8)
        self.assertEqual(out["reference_slot_shapes"]["0x04000003"]["shape"],"string")
        self.assertFalse(out["covers_runtime_instantiation"])
        self.assertNotIn("FixtureSprite",repr(m.StageStorageEvidence((out,),())))

    def test_opaque_storage_records_link_category_without_changing_refusal(self):
        raw,canon,_,child=fixture()
        field=child.FieldList[0].row
        field.Signature=b"\x06\x11\x09"
        ref=Row(TypeNamespace="Fixture",TypeName="Opaque",
                ResolutionScope=link("AssemblyRef",Row(Name="Fixture.Module")))
        raw.refs.append(ref)
        with self.assertRaisesRegex(m.StageStorageError,"^opaque_value_storage$") as error:
            raw.build((m.ASSEMBLY,"","FixtureSprite"),(canon,))
        self.assertEqual(error.exception.private["opaque_origin"],"linked")
        self.assertEqual(error.exception.private["opaque_module"],"Fixture.Module")

    def test_rewired_class_ref_is_storage_only_and_requires_both_pinned_images(self):
        from unittest.mock import patch
        raw,_,_,cls=fixture()
        cls.TypeNamespace,cls.TypeName="Rewired","Fixture"
        ref=Row(TypeNamespace="Rewired",TypeName="Fixture",
                ResolutionScope=link("AssemblyRef",Row(Name=m.REWIRED)))
        base=Row(TypeNamespace="System",TypeName="Object")
        cls.Extends=link("TypeRef",base)
        table=Row(TypeDef=Row(rows=[cls]),TypeRef=Row(rows=[base]))
        image=Row(__data__=b"selected tested linked fixture",net=Row(mdtables=table))
        raw.refs.append(ref)
        def prove(r,module,name):
            if (r,module,name)==(ref,m.REWIRED,"Rewired.Fixture"): return table,cls
            if (r,module,name)==(base,"mscorlib","System.Object"): return None,base
            self.fail("wrong class reference scope")
        raw.scoped=prove
        raw.linked_image=lambda scoped,module:image if scoped is ref.ResolutionScope.row and module==m.REWIRED else self.fail("wrong image")
        coded=(len(raw.refs)<<2)|1
        with patch.object(m,"ASSET_LOADER_GAME_SHA",raw.digest), patch.object(m,"AUDITED_REWIRED_SHA",hashlib.sha256(image.__data__).hexdigest()):
            self.assertEqual(raw.resolve_reference(coded),("0x01000002","Rewired.Fixture"))
            base.TypeName="ValueType"
            with self.assertRaisesRegex(m.StageStorageError,"unverified_rewired_reference_storage"):
                raw.resolve_reference(coded)
            base.TypeName="Object"
            image.__data__+=b"!"
            with self.assertRaisesRegex(m.StageStorageError,"unverified_rewired_reference_storage"):
                raw.resolve_reference(coded)

    def test_local_closed_generic_slot_requires_exact_game_and_clr_parent(self):
        from unittest.mock import patch
        raw,_,_,child=fixture()
        obj=Row(TypeNamespace="System",TypeName="Object")
        child.Extends=link("TypeRef",obj)
        raw.refs.append(obj)
        raw.ref_ids[id(obj)]=len(raw.refs)
        raw.scoped=lambda ref,module,name: (None,obj) if (ref,module,name)==(
            obj,"mscorlib","System.Object") else self.fail("wrong CLR scope")
        raw.tables.GenericParam=Row(rows=[Row(Owner=Row(row=child),Number=0)])
        coded=len(raw.types)<<2
        with self.assertRaisesRegex(m.StageStorageError,"unsupported_generic_storage"):
            raw.resolve_closed_container(coded,1)
        with patch.object(m,"ASSET_LOADER_GAME_SHA",raw.digest):
            self.assertEqual(raw.resolve_closed_container(coded,1),("0x0200035d","FixtureSprite"))
            with self.assertRaisesRegex(m.StageStorageError,"unsupported_generic_storage"):
                raw.resolve_closed_container(coded,2)
            obj.TypeName="ValueType"
            with self.assertRaisesRegex(m.StageStorageError,"unsupported_generic_storage"):
                raw.resolve_closed_container(coded,1)

    def test_linked_ui_primitive_storage_is_proven_from_exact_sdk_metadata(self):
        raw,_,_,child=fixture()
        raw.assembly=m.UNITY_UI+".dll"
        raw.digest=m.AUDITED_UI_SHA
        name="UnityEngine.FixtureEnum"
        ref=Row(TypeNamespace="UnityEngine",TypeName="FixtureEnum",
                ResolutionScope=link("AssemblyRef",Row(Name="UnityEngine.CoreModule")))
        base=Row(TypeNamespace="System",TypeName="Enum")
        field=child.FieldList[0].row
        field.Name="value__"
        field.Signature=b"\x06\x05"
        field.Flags.fdRTSpecialName=field.Flags.fdSpecialName=True
        child.FieldList=child.FieldList[:1]
        child.Extends=link("TypeRef",base)
        table=Row(TypeRef=Row(rows=[base]),Field=Row(rows=[field]))
        def prove(q,module,label):
            if (q,module,label)==(ref,"UnityEngine.CoreModule",name): return table,child
            if (q,module,label)==(base,"mscorlib","System.Enum"): return None,base
            self.fail("wrong linked scope")
        raw.scoped=prove
        self.assertEqual(raw.linked_ui_primitive_value(ref,name),(1,1))
        field.Signature=b"\x06\x0e"
        with self.assertRaisesRegex(m.StageStorageError,"opaque_value_storage"):
            raw.linked_ui_primitive_value(ref,name)
        raw.digest="0"*64
        with self.assertRaisesRegex(m.StageStorageError,"opaque_value_storage"):
            raw.linked_ui_primitive_value(ref,name)

    def test_scope_name_mismatch_records_callsite_and_refuses_before_loading(self):
        raw,_,_,_=fixture()
        ref=Row(TypeNamespace="Fixture",TypeName="Wrong",
                ResolutionScope=link("AssemblyRef",Row(Name="Fixture.Module")))
        raw.scoped=m.RawStorage.scoped.__get__(raw)
        def selected_proof():
            return raw.scoped(ref,"Fixture.Module","Fixture.Other")
        with self.assertRaisesRegex(m.StageStorageError,"^declared_reference_name_mismatch$") as error:
            selected_proof()
        self.assertEqual(error.exception.private["scope_proof"],"selected_proof")
        self.assertEqual(error.exception.private["scope_actual"],"Fixture.Wrong")

    def test_pinned_sequential_layout_preserves_nested_and_array_reference_words(self):
        from unittest.mock import patch
        raw,canon,local,child=fixture()
        val=Row(TypeNamespace="System",TypeName="ValueType")
        raw.refs.append(val)
        raw.ref_ids[id(val)]=2
        prior=raw.scoped
        raw.scoped=lambda r,module,name: (raw.tables,val) if (r,module,name)==(
            val,"mscorlib","System.ValueType") else prior(r,module,name)
        def code(rid):
            coded=rid<<2
            return bytes([0x80|(coded>>8),coded&255])
        next_rid=len(raw.types)+1
        def make(rid,name,signatures):
            flags=copy.copy(local.Flags)
            flags.tdAutoLayout=False
            flags.tdSequentialLayout=True
            fields=[]
            for sig in signatures:
                field=Row(Name="slot",Signature=sig,Flags=Row(fdStatic=False,fdLiteral=False,fdHasFieldRVA=False))
                raw.field_ids[id(field)]=len(raw.field_ids)+1
                fields.append(Row(row=field))
            row=Row(TypeNamespace="",TypeName=name,Extends=link("TypeRef",val),Flags=flags,FieldList=fields)
            raw.types.append(row)
            raw.type_ids[id(row)]=rid
            return row
        inner=make(next_rid,"Inner",(b"\x06\x08",b"\x06\x0e",b"\x06\x02"))
        outer=make(next_rid+1,"Outer",(b"\x06\x02",b"\x06\x11"+code(next_rid),b"\x06\x1d\x0e"))
        child.FieldList[0].row.Signature=b"\x06\x11"+code(next_rid+1)
        key=(m.ASSEMBLY,"","FixtureSprite")
        with self.assertRaisesRegex(m.StageStorageError,"unverified_game_sequential_value"):
            raw.build(key,(canon,))
        with patch.object(m,"ASSET_LOADER_GAME_SHA",raw.digest):
            self.assertEqual(raw.game_sequential_value(inner),(12,4,(4,)))
            proof=raw.build(key,(canon,))
            shape=proof["reference_slot_shapes"]["0x04000002"]
            self.assertEqual((shape["width"],shape["embedded_offsets"]),(20,[8,16]))
            self.assertEqual(proof["fields"]["0x04000003"]["offset"],24)
            outer.FieldList[1].row.Signature=b"\x06\x11"+code(next_rid+1)
            with self.assertRaisesRegex(m.StageStorageError,"unverified_game_sequential_value"):
                raw.build(key,(canon,))

    def test_parent_drift_nonlocal_and_unproven_types_fail_closed(self):
        raw,canon,parent,child=fixture()
        wrong=copy.deepcopy(canon);wrong["fields"]["0x04000001"]["offset"]=1
        with self.assertRaisesRegex(m.StageStorageError,"canonical_parent_conflict"):
            raw.build((m.ASSEMBLY,"","FixtureSprite"),(wrong,))
        for signature,reason in ((b"\x06\x15\x12\x01\x01\x08","unsupported_generic"),
                                 (b"\x06\x0d","unsupported_field"),(b"\x06\x12\x09","unsupported_reference")):
            child.FieldList[0].row.Signature=signature
            with self.subTest(signature=signature), self.assertRaisesRegex(m.StageStorageError,reason):
                raw.build((m.ASSEMBLY,"","FixtureSprite"),(canon,))
        child.FieldList[0].row.Signature=b"\x06\x09"
        child.Extends=link("TypeDef",child)
        with self.assertRaisesRegex(m.StageStorageError,"unverified_component_inheritance"):
            raw.build((m.ASSEMBLY,"","FixtureSprite"),(canon,))
        child.Extends=link("TypeDef",parent)
        with self.assertRaisesRegex(m.StageStorageError,"foreign_script_image"):
            raw.build(("Impostor.dll","","FixtureSprite"),(canon,))


    def test_closed_reference_base_cannot_abort_whole_inventory(self):
        raw,_,_,child=fixture()
        child.Extends=link("TypeSpec",Row(Signature=b"\x15\x12\x09\x01\x08"))
        with self.assertRaisesRegex(m.StageStorageError,"^unsupported_reference_base_shape$"):
            raw.resolve_reference(0x35d<<2)
        reference=Row(TypeNamespace="System",TypeName="Object",
                      ResolutionScope=link("AssemblyRef",Row(Name="mscorlib")))
        raw.refs.append(reference)
        raw.scoped=lambda r,mod,n:(raw.tables,child)
        with self.assertRaisesRegex(m.StageStorageError,"^unsupported_reference_base_shape$"):
            raw.resolve_reference((2<<2)|1)
        child.Extends=link("TypeRef",Row(TypeNamespace="System",TypeName="ValueType"))
        with self.assertRaisesRegex(m.StageStorageError,"^misdeclared_reference_storage$"):
            raw.resolve_reference((2<<2)|1)

    def test_original_shaped_closed_properties_prove_only_reference_slot(self):
        raw,canon,_,component=fixture()
        refs=raw.refs
        def engine_ref(name):
            return Row(TypeNamespace="System",TypeName=name)
        obj,enum=engine_ref("Object"),engine_ref("Enum")
        refs.extend((obj,enum))
        raw.ref_ids.update({id(obj):2,id(enum):3})
        raw.scoped=lambda r,mod,n: (raw.tables,r)
        def td(name,parent=None,fields=()):
            return Row(TypeNamespace="",TypeName=name,Extends=parent,
                       Flags=Row(tdInterface=False),FieldList=fields)
        def code(n):
            return bytes([n]) if n<128 else bytes([0x80|(n>>8),n&255])
        def spec(base,*args):
            return Row(Signature=b"\x15\x12"+code(base<<2)+bytes([len(args)])+
                       b"".join(bytes([k])+code(n<<2) for k,n in args))
        enums=((0x11,0x2e6),(0x11,0x2e5))
        veggie_sig=spec(0x479,(0x12,0x2e7),*enums)
        state_sig=spec(0x47b,*enums)
        raw.tables.TypeSpec=Row(rows=[veggie_sig,state_sig])
        def as_base(rid):
            out=link("TypeSpec",raw.tables.TypeSpec.rows[rid-1])
            out.row_index=rid
            return out
        scalar=Row(row=Row(Name="value__",Signature=b"\x06\x08",
                           Flags=Row(fdStatic=False,fdRTSpecialName=True,fdSpecialName=True,
                                     fdHasFieldRVA=False,fdLiteral=False)))
        definitions={4:td("LevelProperties"),0x2e3:td("Veggies",as_base(1)),
                     0x2e5:td("States",link("TypeRef",enum),[scalar]),
                     0x2e6:td("Pattern",link("TypeRef",enum),[scalar]),
                     0x2e7:td("State",as_base(2)),
                     0x479:td("AbstractLevelProperties`3",link("TypeRef",obj)),
                     0x47b:td("AbstractLevelState`2",link("TypeRef",obj))}
        raw.types.extend(td(f"UnusedExtra{i}") for i in range(0x47b-len(raw.types)))
        for k,r in definitions.items():
            raw.types[k-1]=r
            raw.type_ids[id(r)]=k
        raw.tables.NestedClass=Row(rows=[
            Row(NestedClass=link("TypeDef",definitions[i]),EnclosingClass=link("TypeDef",definitions[o]))
            for i,o in ((0x2e3,4),(0x2e5,0x2e3),(0x2e6,0x2e3),(0x2e7,0x2e3))])
        raw.tables.GenericParam=Row(rows=[Row(Owner=link("TypeDef",definitions[i]),Number=j)
                                         for i,arity in ((0x479,3),(0x47b,2)) for j in range(arity)])
        component.FieldList[0].row.Signature=b"\x06\x12"+code(0x2e3<<2)
        out=raw.build((m.ASSEMBLY,"","FixtureSprite"),(canon,))
        self.assertEqual(out["reference_slot_shapes"]["0x04000002"],
                         {"width":4,"shape":"class","raw_type_token":"0x020002e3"})
        self.assertNotIn("0x020002e3",out["object_sizes"])
        good=veggie_sig.Signature
        for bad in (good[:-1],good+b"\x00",spec(0x47b,(0x12,0x2e7),*enums).Signature,
                    spec(0x479,(0x11,0x2e7),*enums).Signature,
                    spec(0x479,(0x12,0x2e7),enums[0],enums[0]).Signature):
            with self.subTest(bad=bad),self.assertRaisesRegex(m.StageStorageError,
                                                              "^unverified_veggies_closed_reference$"):
                veggie_sig.Signature=bad
                raw.resolve_reference(0x2e3<<2)
        veggie_sig.Signature=good
        definitions[0x2e3].Extends.row_index=2
        with self.assertRaisesRegex(m.StageStorageError,"^unverified_veggies_closed_reference$"):
            raw.resolve_reference(0x2e3<<2)

    def test_direct_engine_root_keeps_only_its_own_fields(self):
        raw,canon,parent,child=fixture()
        child.Extends=parent.Extends
        out=raw.build((m.ASSEMBLY,"","FixtureSprite"),(canon,))
        self.assertEqual(out["object_sizes"],{"0x0200035d":8})
        self.assertEqual(out["inherited_prefixes"],{})
        self.assertEqual(out["fields"]["0x04000002"]["offset"],0)
        self.assertEqual(out["fields"]["0x04000003"]["offset"],4)
        self.assertNotIn("0x04000001",out["fields"])
        self.assertFalse(out["covers_runtime_instantiation"])
        self.assertEqual(out["engine_root_payload_prefix"],0)
        with self.assertRaisesRegex(m.StageStorageError,"canonical_parent_missing"):
            raw.build((m.ASSEMBLY,"","FixtureSprite"),({**canon,"engine_root_payload_prefix":4},))

    def test_direct_engine_root_rejects_name_and_assembly_impostors(self):
        raw,canon,parent,child=fixture()
        child.Extends=parent.Extends
        root=parent.Extends.row
        root.TypeName="Component"
        with self.assertRaisesRegex(m.StageStorageError,"unverified_component_inheritance"):
            raw.build((m.ASSEMBLY,"","FixtureSprite"),(canon,))
        root.TypeName="MonoBehaviour"
        raw.scoped=m.RawStorage.scoped.__get__(raw)
        root.ResolutionScope=link("AssemblyRef",Row(Name="DifferentEngine"))
        with self.assertRaisesRegex(m.StageStorageError,"declared_reference_module_mismatch"):
            raw.build((m.ASSEMBLY,"","FixtureSprite"),(canon,))


    def test_signed_container_storage_checks_arity_and_generic_arguments(self):
        raw,canon,_,child=fixture()
        ref=Row(TypeNamespace="System.Collections.Generic",TypeName="Dictionary`2")
        raw.refs.append(ref)
        obj=Row(TypeNamespace="System",TypeName="Object")
        target=Row(TypeNamespace=ref.TypeNamespace,TypeName=ref.TypeName,Extends=link("TypeDef",obj),
                   Flags=Row(tdAbstract=False,tdInterface=False))
        parameters=[Row(Number=n,Owner=link("TypeDef",target)) for n in (1,0)]
        table=Row(TypeDef=Row(rows=[target,obj]),GenericParam=Row(rows=parameters))
        inherited_scope=raw.scoped
        def scoped(r,mod,name):
            if r is ref:
                self.assertEqual((mod,name),("mscorlib","System.Collections.Generic.Dictionary`2"))
                return table,target
            return inherited_scope(r,mod,name)
        raw.scoped=scoped
        field=child.FieldList[0].row
        field.Signature=bytes.fromhex("0615120902080e")
        out=raw.build((m.ASSEMBLY,"","FixtureSprite"),(canon,))
        self.assertEqual(out["fields"]["0x04000002"]["signature_hex"],field.Signature.hex())
        self.assertEqual(out["reference_slot_shapes"]["0x04000002"],
                         {"width":4,"shape":"closed_generic_class","raw_type_token":"0x01000002"})
        for signature,label in (("0615110902080e","unsupported_generic_storage"),
                                ("061512090108","unsupported_generic_storage"),
                                ("0615120902081300","unsupported_field_storage"),
                                ("0615120902080e08","unsupported_field_storage")):
            field.Signature=bytes.fromhex(signature)
            with self.subTest(signature=signature), self.assertRaisesRegex(m.StageStorageError,label):
                raw.build((m.ASSEMBLY,"","FixtureSprite"),(canon,))
        field.Signature=bytes.fromhex("0615120902080e")
        parameters[0].Number=0
        with self.assertRaisesRegex(m.StageStorageError,"unsupported_generic_storage"):
            raw.build((m.ASSEMBLY,"","FixtureSprite"),(canon,))


    def test_original_profile_closed_delegate_and_hashset_slots(self):
        cases=(
            ("System","Action`1","mscorlib",0x6e4,1,"2001011300","MulticastDelegate"),
            ("System","Action`2","System.Core",0x5c,2,"20020113001301","MulticastDelegate"),
            ("System","Func`1","System.Core",0x5f,1,"20001300","MulticastDelegate"),
            ("System","Func`2","System.Core",0x60,2,"200113011300","MulticastDelegate"),
            ("System","Action`3","System.Core",0x72,3,"200301130013011302","MulticastDelegate"),
            ("System","Func`4","System.Core",0x73,4,"20031303130013011302","MulticastDelegate"),
            ("System.Collections.Generic","HashSet`1","System.Core",0x11,1,None,"Object"),
        )
        for ns,name,mod,rid,n,sig,parent_name in cases:
            with self.subTest(name=name):
                raw,canon,_,child=fixture()
                ref=Row(TypeNamespace=ns,TypeName=name,ResolutionScope=link("AssemblyRef",Row(Name=mod)))
                raw.refs.append(ref)
                parent=Row(TypeNamespace="System",TypeName=parent_name)
                kind="TypeDef" if mod=="mscorlib" else "TypeRef"
                invoke=Row(Name="Invoke",Flags=Row(mdStatic=False),
                           ImplFlags=Row(miRuntime=True),Rva=0,
                           Signature=bytes.fromhex(sig) if sig else b"")
                target=Row(TypeNamespace=ns,TypeName=name,Extends=link(kind,parent),
                           Flags=Row(tdAbstract=False,tdInterface=False,tdSealed=True),
                           FieldList=[],MethodList=[Row(row=invoke)] if sig else [])
                defs=[Row(TypeNamespace="",TypeName="Unrelated") for _ in range(rid)]
                defs[rid-1]=target
                if kind=="TypeDef":
                    defs[0]=parent
                params=[Row(Number=i,Owner=link("TypeDef",target)) for i in range(n)]
                table=Row(TypeDef=Row(rows=defs),TypeRef=Row(rows=[parent] if kind=="TypeRef" else []),
                          GenericParam=Row(rows=params))
                inherited_scope=raw.scoped
                def scoped(r,mn,tn):
                    if r is ref:
                        self.assertEqual((mn,tn),(mod,ns+"."+name))
                        return table,target
                    if r is parent:
                        self.assertEqual((mn,tn),("mscorlib","System."+parent_name))
                        return table,parent
                    return inherited_scope(r,mn,tn)
                raw.scoped=scoped
                field=child.FieldList[0].row
                field.Signature=b"\x06\x15\x12\x09"+bytes([n])+b"\x08"*n
                out=raw.build((m.ASSEMBLY,"","FixtureSprite"),(canon,))
                self.assertEqual(out["reference_slot_shapes"]["0x04000002"],
                                 {"width":4,"shape":"closed_generic_class","raw_type_token":"0x01000002"})
                self.assertFalse(out["covers_runtime_instantiation"])
                if sig:
                    invoke.Signature+=b"\x00"
                    with self.assertRaisesRegex(m.StageStorageError,"unsupported_generic_storage"):
                        raw.build((m.ASSEMBLY,"","FixtureSprite"),(canon,))
                    invoke.Signature=bytes.fromhex(sig)
                defs[rid-1]=None
                with self.assertRaisesRegex(m.StageStorageError,"unsupported_generic_storage"):
                    raw.build((m.ASSEMBLY,"","FixtureSprite"),(canon,))

    def test_fallback_storage_requires_exact_linked_unity_object_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw,canon,_,child=fixture()
            raw.scoped=m.RawStorage.scoped.__get__(raw)
            directory=Path(tmp)
            raw.md.directory=directory
            def asm(name,key=b"",minor=0):
                return Row(Name=name,PublicKey=key,Flags=Row(afPublicKey=False),
                           MajorVersion=1,MinorVersion=minor,BuildNumber=0,RevisionNumber=0,Culture="")
            def typed(ns,name,parent=None):
                return Row(TypeNamespace=ns,TypeName=name,Flags=Row(tdInterface=False),Extends=parent)
            core=asm("UnityEngine.CoreModule")
            audio=asm("UnityEngine.AudioModule")
            clr=asm("mscorlib",m.STRONG_MONO)
            object_ref=typed("UnityEngine","Object")
            object_ref.ResolutionScope=link("AssemblyRef",core)
            system_ref=typed("System","Object")
            system_ref.ResolutionScope=link("AssemblyRef",clr)
            native_ref=typed("UnityEngine","FixtureAuthoredResource")
            native_ref.ResolutionScope=link("AssemblyRef",audio)
            native_target=typed("UnityEngine","FixtureAuthoredResource",link("TypeRef",object_ref))
            engine_target=typed("UnityEngine","Object",link("TypeRef",system_ref))
            clr_target=typed("System","Object")
            def table(assembly,defs,refs=()):
                return Row(Assembly=Row(rows=[assembly]),TypeDef=Row(rows=defs),TypeRef=Row(rows=refs))
            images={
                "UnityEngine.AudioModule.dll":table(audio,[native_target],[object_ref]),
                "UnityEngine.CoreModule.dll":table(core,[engine_target],[system_ref]),
                "mscorlib.dll":table(clr,[clr_target]),
            }
            raw.md.load=lambda p: Row(net=Row(mdtables=images[p.name]))
            for name in images:
                (directory/name).touch()
            raw.refs.append(native_ref)
            child.FieldList[0].row.Signature=b"\x06\x12\x09"
            # Keep original base root semantics and the exact fixture's root check.
            base=raw.refs[0]
            base.ResolutionScope=link("AssemblyRef",core)
            engine_mono=typed("UnityEngine","MonoBehaviour",link("TypeDef",engine_target))
            images["UnityEngine.CoreModule.dll"].TypeDef.rows.append(engine_mono)
            cap=raw.build((m.ASSEMBLY,"","FixtureSprite"),(canon,))
            self.assertEqual(cap["reference_slot_shapes"]["0x04000002"],
                             {"shape":"class","raw_type_token":"0x01000002","width":4})
            raw.external_cache.clear()
            raw.engine_object_cache.clear()
            images["UnityEngine.AudioModule.dll"].Assembly.rows[0]=asm("UnityEngine.AudioModule",minor=1)
            with self.assertRaisesRegex(m.StageStorageError,"linked_reference_identity_mismatch") as err:
                raw.build((m.ASSEMBLY,"","FixtureSprite"),(canon,))
            self.assertEqual(err.exception.private["type_token"],"0x01000002")
            self.assertEqual(err.exception.private["field_token"],"0x04000002")
            self.assertNotIn("FixtureAuthoredResource",str(err.exception))
            evidence=m.StageStorageEvidence((),((("s","n","secret"),str(err.exception)),),
                                            ((("s","n","secret"),err.exception.private),))
            self.assertNotIn("secret",repr(evidence))
            self.assertNotIn("FixtureAuthoredResource",repr(evidence.safe_counts()))
            images["UnityEngine.AudioModule.dll"].Assembly.rows[0]=audio
            native_target.Extends=link("TypeRef",system_ref)
            images["UnityEngine.AudioModule.dll"].TypeRef.rows=[object_ref,system_ref]
            with self.assertRaisesRegex(m.StageStorageError,"engine_reference_inheritance_unverified"):
                raw.build((m.ASSEMBLY,"","FixtureSprite"),(canon,))

    def test_nested_typeref_must_match_exact_declaring_chain_and_outright_reject_clr_guess(self):
        raw,_,_,_=fixture()
        def ref(ns,name,scope):
            return Row(TypeNamespace=ns,TypeName=name,ResolutionScope=scope)
        def linked(ns,name):
            return Row(TypeNamespace=ns,TypeName=name)
        module=Row(Name="UnityEngine.ParticleSystemModule")
        outer=ref("UnityEngine","FixtureRoot",link("AssemblyRef",module))
        nested=ref("","FixtureNested",link("TypeRef",outer))
        raw.refs.extend((outer,nested))
        raw.ref_ids={id(r):i for i,r in enumerate(raw.refs,1)}
        source=linked("UnityEngine","FixtureRoot")
        target=linked("","FixtureNested")
        fake_owner=linked("UnityEngine","Other")
        edge=Row(EnclosingClass=Row(row=source),NestedClass=Row(row=target))
        raw_table=Row(TypeDef=Row(rows=[source,target,fake_owner]),NestedClass=Row(rows=[edge]))
        def scoped(ref,module,name):
            self.assertIs(ref,outer)
            self.assertEqual((module,name),("UnityEngine.ParticleSystemModule","UnityEngine.FixtureRoot"))
            return raw_table,source
        raw.scoped=scoped
        visited=[]
        raw.prove_engine_object=lambda *args:visited.append(args)
        self.assertEqual(raw.resolve_reference((3<<2)|1),
                         ("0x01000003","UnityEngine.FixtureRoot+FixtureNested"))
        self.assertEqual(visited,[(raw_table,target,str(module.Name))])
        edge.EnclosingClass.row=fake_owner
        with self.assertRaisesRegex(m.StageStorageError,"nested_reference_linked_owner_unverified"):
            raw.resolve_reference((3<<2)|1)
        outer.ResolutionScope.row.Name="mscorlib"
        with self.assertRaisesRegex(m.StageStorageError,"nested_reference_clr_storage_unverified") as err:
            raw.resolve_reference((3<<2)|1)
        self.assertEqual(err.exception.private["scope_kind"],"TypeRef")
        self.assertNotIn("FixtureNested",str(err.exception))
        nested.ResolutionScope=link("ModuleRef",Row(Name="opaque.netmodule"))
        with self.assertRaisesRegex(m.StageStorageError,"unsupported_module_ref_typeref"):
            raw.resolve_reference((3<<2)|1)

    def test_original_system_core_action_requires_signed_exact_non_generic_delegate(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw,_,_,_=fixture()
            raw.scoped=m.RawStorage.scoped.__get__(raw)
            raw.md.directory=Path(tmp)
            def asm(name,key):
                return Row(Name=name,PublicKey=key,Flags=Row(afPublicKey=False),
                           MajorVersion=1,MinorVersion=0,BuildNumber=0,RevisionNumber=0,Culture="")
            clr=asm("mscorlib",m.STRONG_MONO)
            core=asm("System.Core",m.STRONG_MONO)
            parent_ref=Row(TypeNamespace="System",TypeName="MulticastDelegate",
                           ResolutionScope=link("AssemblyRef",clr))
            original_ref=Row(TypeNamespace="System",TypeName="Action",ResolutionScope=link("AssemblyRef",core))
            invoke=Row(Name="Invoke",Flags=Row(mdStatic=False),ImplFlags=Row(miRuntime=True),
                       Rva=0,Signature=b"\x20\x00\x01")
            action=Row(TypeNamespace="System",TypeName="Action",
                       Flags=Row(tdSealed=True,tdInterface=False,tdAbstract=False),Extends=link("TypeRef",parent_ref),
                       FieldList=[],MethodList=[Row(row=invoke)])
            reserved=[Row(TypeNamespace="",TypeName=f"Placeholder{i}") for i in range(0x5a)]
            clr_target=Row(TypeNamespace="System",TypeName="MulticastDelegate")
            images={
                "System.Core.dll":Row(Assembly=Row(rows=[core]),TypeDef=Row(rows=[*reserved,action]),
                                      TypeRef=Row(rows=[parent_ref])),
                "mscorlib.dll":Row(Assembly=Row(rows=[clr]),TypeDef=Row(rows=[clr_target])),
            }
            raw.md.load=lambda p:Row(net=Row(mdtables=images[p.name]))
            for name in images:
                (raw.md.directory/name).touch()
            raw.refs.append(original_ref)
            self.assertEqual(raw.resolve_reference((2<<2)|1),("0x01000002","System.Action"))
            invoke.ImplFlags.miRuntime=False
            with self.assertRaisesRegex(m.StageStorageError,"system_core_action_unverified_invoke"):
                raw.resolve_reference((2<<2)|1)
            invoke.ImplFlags.miRuntime=True
            action.Flags.tdSealed=False
            with self.assertRaisesRegex(m.StageStorageError,"system_core_action_unverified_definition"):
                raw.resolve_reference((2<<2)|1)
            action.Flags.tdSealed=True
            core.PublicKey=b"forgery"
            raw.external_cache.clear()
            with self.assertRaisesRegex(m.StageStorageError,"unsigned_clr_scope"):
                raw.resolve_reference((2<<2)|1)


class LinkedUnityUiStorageTests(unittest.TestCase):
    def linked_fixture(self,directory):
        raw,canon,parent,child=fixture()
        def assembly(name):
            return Row(Name=name,MajorVersion=1,MinorVersion=2,BuildNumber=3,RevisionNumber=4,
                       Culture="",PublicKey=b"",Flags=Row(afPublicKey=False))
        ui_identity=assembly(m.UNITY_UI)
        core_identity=assembly("UnityEngine.CoreModule")
        ui_ref=copy.deepcopy(ui_identity)
        core_ref=copy.deepcopy(core_identity)
        raw.tables.AssemblyRef=Row(rows=[ui_ref,core_ref])
        raw.refs[0].ResolutionScope=link("AssemblyRef",core_ref)
        core_type=Row(TypeNamespace="UnityEngine",TypeName="MonoBehaviour")
        engine_ref=Row(TypeNamespace="UnityEngine",TypeName="MonoBehaviour",
                       ResolutionScope=link("AssemblyRef",core_ref))
        local_ref=Row(TypeNamespace="UnityEngine.EventSystems",TypeName="UIBehaviour",
                      ResolutionScope=link("AssemblyRef",ui_ref))
        raw.refs.append(local_ref)
        raw.ref_ids[id(local_ref)]=2
        external_base=copy.copy(parent)
        external_base.TypeName="UIBehaviour"
        external_base.TypeNamespace="UnityEngine.EventSystems"
        external_base.Extends=link("TypeRef",engine_ref)
        external_base.FieldList=[]
        external_leaf=copy.copy(child)
        external_leaf.TypeName="SyntheticControl"
        external_leaf.TypeNamespace="UnityEngine.UI"
        external_leaf.Extends=link("TypeDef",external_base)
        external_leaf.FieldList=[child.FieldList[0]]
        own=external_leaf.FieldList[0].row
        # Deliberate same numeric TypeDef/Field RID as the game base,
        # with different fields and payload; RID namespaces cannot alias.
        ui_types=[copy.copy(t) for t in raw.types[:0x35b]]+[external_leaf,external_base]
        ui_fields=[own]
        ui_tables=Row(TypeDef=Row(rows=ui_types),TypeRef=Row(rows=[engine_ref]),Field=Row(rows=ui_fields),
                      Assembly=Row(rows=[ui_identity]))
        core_tables=Row(TypeDef=Row(rows=[core_type]),Assembly=Row(rows=[core_identity]))
        ui=Row(net=Row(mdtables=ui_tables),__data__=b"controlled UI bytes")
        for module in (m.UNITY_UI,"UnityEngine.CoreModule"):
            (directory/(module+".dll")).write_bytes(b"synthetic fixture")
        raw.md.directory=directory
        raw.md.load=lambda path:ui if path.name==m.UNITY_UI+".dll" else Row(net=Row(mdtables=core_tables))
        del raw.scoped
        return raw,canon,child,local_ref,external_base,external_leaf,ui_identity

    def test_foreign_layout_uses_scoped_tokens_not_game_offsets(self):
        from tools.cuphead_builder.cuphead_boot_prefab_abi import linked_ui_layouts
        with tempfile.TemporaryDirectory() as directory:
            raw,canon,_,_,_,_,identity=self.linked_fixture(Path(directory))
            foreign=raw.linked_ui()
            scope=(m.UNITY_UI+".dll","UnityEngine.UI","SyntheticControl")
            result=foreign.build(scope,(canon,))
            abi=result["authoritative_component"]
            self.assertEqual(abi["typedef_token"],int(m.BASE,16))
            self.assertEqual(result["fields"]["0x04000001"]["symbol"],"UnityEngine.UI.SyntheticControl::other")
            self.assertEqual(result["fields"]["0x04000001"]["offset"],0)
            self.assertEqual(abi["instance_payload_bytes"],4)
            self.assertNotEqual(abi["assembly_sha256"],raw.digest)
            mocked={"owners":[{"components":[{"kind":"MonoBehaviour","script":list(scope)}]*2}]}
            inventory=linked_ui_layouts(mocked,raw,(canon,))
            self.assertEqual((inventory["source_rows"],inventory["verified_rows"],len(inventory["layouts"])),(2,2,1))
            self.assertEqual(inventory["component_slots"],[[0,0],[1,0]])
            self.assertFalse(inventory["execution"])
            identity.RevisionNumber+=1
            with self.assertRaisesRegex(m.StageStorageError,"linked_reference_identity_mismatch"):
                raw.linked_ui()

    def test_game_external_prefix_requires_empty_linked_base(self):
        with tempfile.TemporaryDirectory() as directory:
            raw,canon,child,ref,external_base,leaf,_=self.linked_fixture(Path(directory))
            child.Extends=link("TypeRef",ref)
            scope=(m.ASSEMBLY,"","FixtureSprite")
            result=raw.build(scope,(canon,))
            self.assertEqual(result["fields"]["0x04000002"]["offset"],0)
            self.assertEqual(result["authoritative_component"]["instance_payload_bytes"],8)
            external_base.FieldList=leaf.FieldList
            with self.assertRaisesRegex(m.StageStorageError,"unverified_ui_zero_prefix"):
                raw.build(scope,(canon,))

    def test_scoped_ui_storage_slots_allocate_without_game_rid_alias(self):
        import os
        from tools.cuphead_builder.cuphead_boot_prefab_abi import (
            UI_NATIVE_BASE,bind_linked_ui,collect,emit,linked_ui_layouts,
        )
        from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11
        with tempfile.TemporaryDirectory() as directory:
            raw,canon,_,_,_,_,_=self.linked_fixture(Path(directory))
            source={"original_assembly_sha256":raw.digest,"owners":[{"components":[
                {"kind":"Transform"},
                {"kind":"MonoBehaviour","script":[m.ASSEMBLY,"","AbstractMonoBehaviour"]},
                {"kind":"MonoBehaviour","script":[m.UNITY_UI,"UnityEngine.UI","SyntheticControl"]}]}]}
            def managed(key):
                return raw.build(key,(canon,))["authoritative_component"]
            ui=linked_ui_layouts(source,raw,(canon,))
            report=collect(source,raw.digest,{"GameObject":4,"Transform":4},managed)
            self.assertIsNone(report["components"][2])
            for bad in ("digest","order","slot","rid"):
                forged=copy.deepcopy(ui)
                if bad=="digest":
                    forged["linked_image_sha256"]="e"*64
                elif bad=="order":
                    forged["component_slots"]*=2
                    forged["verified_rows"]=forged["source_rows"]=2
                elif bad=="slot":
                    forged["component_slots"][0][0]=1
                elif bad=="rid":
                    forged["layouts"][0]["authoritative_component"]["typedef_token"]=0x02a0035c
                with self.subTest(bad=bad),self.assertRaisesRegex(ValueError,"boot_ui_"):
                    bind_linked_ui(source,report,forged)
                self.assertIsNone(report["components"][2])
            bind_linked_ui(source,report,ui)
            base_rid=int(m.BASE,16)&0xffffff
            tag=UI_NATIVE_BASE|base_rid
            self.assertEqual(report["components"][2],(0,tag,4))
            self.assertEqual(report["components"][1][1],int(m.BASE,16))
            self.assertEqual(report["counts"]["foreign_script"],0)
            self.assertEqual(report["counts"]["foreign_ui_bound"],1)
            self.assertEqual(ui["runtime_storage_tags"][0]["native_tag"],tag)
            if not os.getenv("ARM11_CC"):
                return
            run_private_arm11(emit(report)+r'''
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
static _Alignas(8) unsigned char arena[160];
static const CupPrefabOwnerSpec owner={
    4,UINT32_MAX,1,CUP_U_TRANSFORM_PLAIN,0,
    {{0,0,0},{0,0,0,0x3f800000u},{0x3f800000u,0x3f800000u,0x3f800000u}}
};
int main(void){
    unsigned char *owners[1],*out[3];
    if(!cup_rt_bind_arena(arena,sizeof arena) ||
       !cup_u_materialize_prefab_structure(cup_rt_generation(),&owner,1,cup_boot_prefab_component_abi,
                                          cup_boot_prefab_component_abi_count,owners,out)) return 1;
    if(cup_rt_typeof(out[1])!=0x0200035cu || cup_rt_typeof(out[2])!=0x02a0035cu ||
       !cup_u_is_registered_component(out[1],0x0200035cu) ||
       !cup_u_is_registered_component(out[2],0x02a0035cu) ||
       cup_u_is_registered_component(out[2],0x0200035cu)) return 2;
    return 0;
}
''',os.environ["ARM11_CC"],extra_sources=("cuphead_prefab_materialize.c","cuphead_prefab_reference_boot.c"))

    def test_linked_color_requires_four_original_float_fields(self):
        raw,_,_,_=fixture()
        color=Row(TypeNamespace="UnityEngine",TypeName="Color")
        signed=Row(Name="mscorlib",MajorVersion=4,MinorVersion=0,BuildNumber=0,RevisionNumber=0,
                   Culture="",PublicKey=m.STRONG_MONO,Flags=Row(afPublicKey=False))
        value_ref=Row(TypeNamespace="System",TypeName="ValueType",ResolutionScope=link("AssemblyRef",signed))
        color.Extends=link("TypeRef",value_ref)
        color.FieldList=[Row(row=Row(Name=n,Signature=b"\x06\x0c",Flags=Row(fdStatic=False))) for n in "rgba"]
        raw.refs.append(color)
        raw.scoped=lambda ref,module,name:(raw.tables,ref)
        raw.md.value_layout=lambda table,target:(16,4,(),tuple((i,4) for i in range(0,16,4)))
        self.assertEqual(raw.value_shape((2<<2)|1),(16,4))
        color.FieldList[0].row.Signature=b"\x06\x08"
        with self.assertRaisesRegex(m.StageStorageError,"opaque_value_storage"):
            raw.value_shape((2<<2)|1)

    def test_ui_can_follow_exact_unity_facade_export_but_not_a_decoy(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            raw,canon,_,_,_,_,_=self.linked_fixture(root)
            original_load=raw.md.load
            ui=original_load(root/"UnityEngine.UI.dll")
            ui_core_ref=ui.net.mdtables.TypeRef.rows[0]
            core_ref=ui_core_ref.ResolutionScope.row
            unity=copy.deepcopy(core_ref)
            unity.Name="UnityEngine"
            ui_core_ref.ResolutionScope=link("AssemblyRef",copy.deepcopy(unity))
            export=Row(TypeNamespace="UnityEngine",TypeName="MonoBehaviour",Flags=Row(tdForwarder=True),
                       Implementation=link("AssemblyRef",core_ref))
            facade=Row(Assembly=Row(rows=[unity]),TypeDef=Row(rows=[]),
                       AssemblyRef=Row(rows=[core_ref]),ExportedType=Row(rows=[export]))
            (root/"UnityEngine.dll").write_bytes(b"controlled forwarder")
            raw.md.load=lambda path:Row(net=Row(mdtables=facade)) if path.name=="UnityEngine.dll" else original_load(path)
            scope=(m.UNITY_UI+".dll","UnityEngine.UI","SyntheticControl")
            self.assertEqual(raw.linked_ui().build(scope,(canon,))["authoritative_component"]["instance_payload_bytes"],4)
            for bad in ("unlisted", "ambiguous", "wrong-module", "not-forwarder"):
                export.Implementation=link("AssemblyRef",core_ref)
                facade.ExportedType.rows=[export]
                export.Flags.tdForwarder=True
                facade.AssemblyRef.rows=[core_ref]
                if bad=="unlisted":
                    export.Implementation.row=copy.deepcopy(core_ref)
                elif bad=="ambiguous":
                    facade.ExportedType.rows.append(export)
                elif bad=="wrong-module":
                    to=copy.deepcopy(core_ref)
                    to.Name="UnityEngine.PhysicsModule"
                    export.Implementation.row=to
                    facade.AssemblyRef.rows=[to]
                else:
                    export.Flags.tdForwarder=False
                with self.subTest(bad=bad),self.assertRaisesRegex(m.StageStorageError,
                    "unverified_engine_forwarder|declared_reference_module_mismatch"):
                    raw.linked_ui().build(scope,(canon,))

    def test_linked_sequential_ui_value_excludes_reference_or_custom_pack(self):
        with tempfile.TemporaryDirectory() as directory:
            raw,_,_,_,_,_,_=self.linked_fixture(Path(directory))
            ui=raw.linked_ui()
            struct=copy.copy(ui.types[0])
            struct.TypeName="FixtureState"
            struct.Flags=Row(tdAutoLayout=False,tdSequentialLayout=True,tdExplicitLayout=False,tdInterface=False)
            value_ref=Row(TypeNamespace="System",TypeName="ValueType")
            struct.Extends=link("TypeRef",value_ref)
            def field(name,signature):
                return Row(Name=name,Signature=signature,Flags=Row(fdStatic=False,fdHasFieldRVA=False,fdLiteral=False))
            own=[field("flag",b"\x06\x02"),field("weight",b"\x06\x0c")]
            struct.FieldList=[Row(row=f) for f in own]
            ui.types.append(struct)
            ui.type_ids[id(struct)]=len(ui.types)
            for i,f in enumerate(own,2):
                ui.fields.append(f)
                ui.field_ids[id(f)]=i
            old=ui.scoped
            ui.scoped=lambda ref,module,name:(ui.tables,ref) if ref is value_ref else old(ref,module,name)
            coded=len(ui.types)<<2
            self.assertEqual(ui.value_shape(coded),(8,4))
            own[1].Signature=b"\x06\x0e"
            with self.assertRaisesRegex(m.StageStorageError,"unsupported_ui_value_reference"):
                ui.value_shape(coded)
            own[1].Signature=b"\x06\x0c"
            ui.explicit.add(id(struct))
            with self.assertRaisesRegex(m.StageStorageError,"unsupported_ui_value_layout"):
                ui.value_shape(coded)

    def test_exact_unity_event_delegate_reference_does_not_require_unity_object_base(self):
        raw,_,_,_=fixture()
        core=Row(Name="UnityEngine.CoreModule")
        mono=Row(Name="mscorlib")
        requested=Row(TypeNamespace="UnityEngine.Events",TypeName="UnityAction",ResolutionScope=link("AssemblyRef",core))
        parent=Row(TypeNamespace="System",TypeName="MulticastDelegate",ResolutionScope=link("AssemblyRef",mono))
        invoke=Row(Name="Invoke",Flags=Row(mdStatic=False),ImplFlags=Row(miRuntime=True),Rva=0,
                   Signature=b"\x20\x00\x01")
        action=Row(TypeNamespace=requested.TypeNamespace,TypeName=requested.TypeName,
                   Flags=Row(tdInterface=False,tdSealed=True,tdAbstract=False),FieldList=[],
                   Extends=link("TypeRef",parent),MethodList=[Row(row=invoke)])
        core_table=Row(TypeRef=Row(rows=[parent]))
        raw.refs.append(requested)
        calls=[]
        def scoped(ref,module,name):
            calls.append((module,name))
            if ref is requested:
                return core_table,action
            self.assertIs(ref,parent)
            self.assertEqual((module,name),("mscorlib","System.MulticastDelegate"))
            return raw.tables,parent
        raw.scoped=scoped
        self.assertEqual(raw.resolve_reference((2<<2)|1),("0x01000002","UnityEngine.Events.UnityAction"))
        self.assertEqual(calls[1],("mscorlib","System.MulticastDelegate"))
        invoke.Signature=b"\x20\x01\x01\x08"
        with self.assertRaisesRegex(m.StageStorageError,"unverified_engine_event_reference"):
            raw.resolve_reference((2<<2)|1)

    def test_linked_tween_reference_needs_struct_constraint_and_actual_implementation(self):
        with tempfile.TemporaryDirectory() as directory:
            raw,canon,_,_,_,_,_=self.linked_fixture(Path(directory))
            ui=raw.linked_ui()
            def system(name):
                out=Row(TypeNamespace="System",TypeName=name)
                ui.refs.append(out)
                ui.ref_ids[id(out)]=len(ui.refs)
                return out
            obj,struct=system("Object"),system("ValueType")
            def typedef(fullname,parent=None,interface=False):
                namespace,name=fullname.rsplit(".",1)
                out=Row(TypeNamespace=namespace,TypeName=name,Extends=parent,
                        Flags=Row(tdInterface=interface,tdAbstract=interface))
                ui.types.append(out)
                ui.type_ids[id(out)]=len(ui.types)
                return out
            runner=typedef(m.TWEEN_RUNNER,link("TypeRef",obj))
            contract=typedef(m.TWEEN_INTERFACE,interface=True)
            tween=typedef("UnityEngine.UI.CoroutineTween.ColorTween",link("TypeRef",struct))
            g=Row(Owner=link("TypeDef",runner),Number=0,Flags=Row(
                gpNotNullableValueTypeConstraint=True,gpDefaultConstructorConstraint=True,gpReferenceTypeConstraint=False))
            ui.tables.GenericParam=Row(rows=[g])
            ui.tables.GenericParamConstraint=Row(rows=[Row(Owner=link("GenericParam",g),Constraint=link("TypeDef",contract)),
                                                       Row(Owner=link("GenericParam",g),Constraint=link("TypeRef",struct))])
            ui.tables.InterfaceImpl=Row(rows=[Row(Class=link("TypeDef",tween),Interface=link("TypeDef",contract))])
            ui.generic.add(id(runner))
            orig=ui.scoped
            def scope(ref,module,name):
                if ref in (obj,struct):
                    self.assertEqual((module,name),("mscorlib","System."+ref.TypeName))
                    return ui.tables,ref
                return orig(ref,module,name)
            ui.scoped=scope
            typedefs=ui.type_ids
            def coded(n):
                self.assertGreaterEqual(n,128)
                return bytes([0x80|(n>>8),n&255])
            signature=b"\x06\x15\x12"+coded(typedefs[id(runner)]<<2)+b"\x01\x11"+coded(typedefs[id(tween)]<<2)
            leaf=next(t for t in ui.types if str(t.TypeName)=="SyntheticControl")
            leaf.FieldList[0].row.Signature=signature
            identity=(m.UNITY_UI+".dll","UnityEngine.UI","SyntheticControl")
            layout=ui.build(identity,(canon,))
            self.assertEqual(layout["authoritative_component"]["instance_payload_bytes"],4)
            self.assertEqual(layout["reference_slot_shapes"]["0x04000001"]["shape"],"closed_generic_class")
            ui.tables.InterfaceImpl.rows=[]
            with self.assertRaisesRegex(m.StageStorageError,"unverified_ui_tween_storage"):
                ui.build(identity,(canon,))

    def test_rect_offset_reference_is_exact_core_module_class_not_unity_object(self):
        raw,_,_,_=fixture()
        known=Row(TypeNamespace="UnityEngine",TypeName="RectOffset",
                  ResolutionScope=link("AssemblyRef",Row(Name="UnityEngine.CoreModule")))
        parent=Row(TypeNamespace="System",TypeName="Object")
        target=Row(TypeNamespace="UnityEngine",TypeName="RectOffset",Flags=Row(tdInterface=False,tdAbstract=False),
                   Extends=link("TypeRef",parent))
        core=Row(TypeRef=Row(rows=[parent]))
        raw.refs.append(known)
        def scoped(ref,module,name):
            if ref is known:
                self.assertEqual((module,name),("UnityEngine.CoreModule","UnityEngine.RectOffset"))
                return core,target
            self.assertIs(ref,parent)
            self.assertEqual((module,name),("mscorlib","System.Object"))
            return raw.tables,parent
        raw.scoped=scoped
        self.assertEqual(raw.resolve_reference((2<<2)|1),("0x01000002","UnityEngine.RectOffset"))
        target.Flags.tdInterface=True
        with self.assertRaisesRegex(m.StageStorageError,"unverified_plain_engine_reference"):
            raw.resolve_reference((2<<2)|1)

    def test_nested_closed_cull_event_has_real_generic_parent_and_exact_argument(self):
        with tempfile.TemporaryDirectory() as directory:
            raw,canon,_,_,_,_,_=self.linked_fixture(Path(directory))
            ui=raw.linked_ui()
            leaf=next(t for t in ui.types if str(t.TypeName)=="SyntheticControl")
            def addtd(namespace,name,abstract=False):
                row=Row(TypeNamespace=namespace,TypeName=name,
                        Flags=Row(tdInterface=False,tdAbstract=abstract))
                ui.types.append(row)
                ui.type_ids[id(row)]=len(ui.types)
                return row
            outer=addtd("UnityEngine.UI","MaskableGraphic",True)
            event=addtd("","CullStateChangedEvent")
            clr_object=Row(TypeNamespace="System",TypeName="Object")
            core_base=Row(TypeNamespace="UnityEngine.Events",TypeName="UnityEventBase",
                          Extends=link("TypeRef",clr_object),Flags=Row(tdInterface=False,tdAbstract=True))
            core_generic=Row(TypeNamespace="UnityEngine.Events",TypeName="UnityEvent`1",
                             Extends=link("TypeDef",core_base),Flags=Row(tdInterface=False,tdAbstract=False))
            core_ref=Row(TypeNamespace="UnityEngine.Events",TypeName="UnityEvent`1")
            core_table=Row(TypeDef=Row(rows=[core_base,core_generic]),TypeRef=Row(rows=[clr_object]),
                           GenericParam=Row(rows=[Row(Owner=link("TypeDef",core_generic),Number=0)]))
            ui.refs.append(core_ref)
            ui.ref_ids[id(core_ref)]=len(ui.refs)
            base=(len(ui.refs)<<2)|1
            spec=Row(Signature=bytes([0x15,0x12,base,1,2]))
            ui.tables.TypeSpec=Row(rows=[spec])
            event.Extends=link("TypeSpec",spec)
            ui.tables.NestedClass=Row(rows=[Row(NestedClass=link("TypeDef",event),
                                              EnclosingClass=link("TypeDef",outer))])
            before=ui.scoped
            def scoped(ref,module,name):
                if ref is core_ref:
                    self.assertEqual((module,name),("UnityEngine.CoreModule","UnityEngine.Events.UnityEvent`1"))
                    return core_table,core_generic
                if ref is clr_object:
                    self.assertEqual((module,name),("mscorlib","System.Object"))
                    return core_table,clr_object
                return before(ref,module,name)
            ui.scoped=scoped
            code=ui.type_ids[id(event)]<<2
            leaf.FieldList[0].row.Signature=bytes([6,0x12,0x80|(code>>8),code&255])
            out=ui.build((m.UNITY_UI+".dll","UnityEngine.UI","SyntheticControl"),(canon,))
            self.assertEqual(out["reference_slot_shapes"]["0x04000001"]["shape"],"class")
            spec.Signature=spec.Signature[:-1]+b"\x08"
            with self.assertRaisesRegex(m.StageStorageError,"unverified_ui_closed_event"):
                ui.resolve_reference(code)

    def test_core_tracker_requires_exact_embedded_list_reference(self):
        with tempfile.TemporaryDirectory() as directory:
            raw,canon,_,_,_,_,_=self.linked_fixture(Path(directory))
            ui=raw.linked_ui()
            value=Row(TypeNamespace="System",TypeName="ValueType")
            list_ref=Row(TypeNamespace="System.Collections.Generic",TypeName="List`1")
            tracker_ref=Row(TypeNamespace="UnityEngine",TypeName="DrivenRectTransformTracker")
            rect=Row(TypeNamespace="UnityEngine",TypeName="RectTransform",Flags=Row(tdInterface=False))
            obj=Row(TypeNamespace="System",TypeName="Object")
            actual_list=Row(TypeNamespace=list_ref.TypeNamespace,TypeName=list_ref.TypeName,
                            Extends=link("TypeDef",obj),Flags=Row(tdInterface=False,tdAbstract=False))
            list_table=Row(TypeDef=Row(rows=[obj,actual_list]),
                           GenericParam=Row(rows=[Row(Owner=link("TypeDef",actual_list),Number=0)]))
            member=Row(Name="m_Tracked",Signature=b"\x06\x15\x12\x09\x01\x12\x08",
                       Flags=Row(fdStatic=False,fdHasFieldRVA=False,fdLiteral=False))
            tracker=Row(TypeNamespace=tracker_ref.TypeNamespace,TypeName=tracker_ref.TypeName,
                        Extends=link("TypeRef",value),FieldList=[Row(row=member)],
                        Flags=Row(tdAutoLayout=False,tdExplicitLayout=False,tdSequentialLayout=True))
            core=Row(TypeDef=Row(rows=[tracker,rect]),TypeRef=Row(rows=[value,list_ref]),Field=Row(rows=[member]))
            ui.refs.append(tracker_ref)
            arguments=[(tracker_ref,"UnityEngine.CoreModule",m.UI_TRACKER,core,tracker),
                       (value,"mscorlib","System.ValueType",list_table,value),
                       (list_ref,"mscorlib","System.Collections.Generic.List`1",list_table,actual_list)]
            previous=ui.scoped
            def scoped(ref,module,name):
                for source,expected_module,expected_name,table,selected in arguments:
                    if ref is source:
                        self.assertEqual((module,name),(expected_module,expected_name))
                        return table,selected
                return previous(ref,module,name)
            ui.scoped=scoped
            leaf=next(t for t in ui.types if str(t.TypeName)=="SyntheticControl")
            leaf.FieldList[0].row.Signature=bytes([6,0x11,(len(ui.refs)<<2)|1])
            layout=ui.build((m.UNITY_UI+".dll","UnityEngine.UI","SyntheticControl"),(canon,))
            self.assertEqual(layout["reference_slot_shapes"]["0x04000001"]["shape"],"embedded_ref_value")
            self.assertEqual(layout["authoritative_component"]["instance_payload_bytes"],4)
            member.Signature=member.Signature[:-1]+b"\x04"
            with self.assertRaisesRegex(m.StageStorageError,"unverified_driven_rect_tracker"):
                ui.value_shape((len(ui.refs)<<2)|1)

    def test_text_anchor_enum_stays_signed_32_bits_from_linked_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            raw,canon,_,_,_,_,_=self.linked_fixture(Path(directory))
            ui=raw.linked_ui()
            leaf=next(t for t in ui.types if str(t.TypeName)=="SyntheticControl")
            module=Row(Name="UnityEngine.TextRenderingModule")
            ref=Row(TypeNamespace="UnityEngine",TypeName="TextAnchor",ResolutionScope=link("AssemblyRef",module))
            parent=Row(TypeNamespace="System",TypeName="Enum")
            value=Row(Name="value__",Signature=b"\x06\x08",Flags=Row(fdStatic=False,fdRTSpecialName=True,
                       fdSpecialName=True,fdHasFieldRVA=False,fdLiteral=False))
            target=Row(TypeNamespace="UnityEngine",TypeName="TextAnchor",Flags=Row(tdInterface=False,tdAbstract=False),
                       Extends=link("TypeRef",parent),FieldList=[Row(row=value)])
            table=Row(TypeRef=Row(rows=[parent]),Field=Row(rows=[value]))
            ui.refs.append(ref)
            ui.ref_ids[id(ref)]=len(ui.refs)
            orig=ui.scoped
            def scoped(selected,image,name):
                if selected is ref:
                    self.assertEqual((image,name),("UnityEngine.TextRenderingModule","UnityEngine.TextAnchor"))
                    return table,target
                if selected is parent:
                    self.assertEqual((image,name),("mscorlib","System.Enum"))
                    return table,parent
                return orig(selected,image,name)
            ui.scoped=scoped
            leaf.FieldList[0].row.Signature=bytes([6,0x11,(len(ui.refs)<<2)|1])
            key=(m.UNITY_UI+".dll","UnityEngine.UI","SyntheticControl")
            result=ui.build(key,(canon,))
            self.assertEqual(result["verified_i32_enum_fields"],["0x04000001"])
            self.assertEqual(result["authoritative_component"]["instance_payload_bytes"],4)
            value.Signature=b"\x06\x09"
            with self.assertRaisesRegex(m.StageStorageError,"unverified_engine_i32_enum"):
                ui.build(key,(canon,))

    def test_fieldless_tracker_requires_exact_one_byte_size_and_is_not_a_gc_ref(self):
        with tempfile.TemporaryDirectory() as directory:
            raw,canon,_,_,_,_,_=self.linked_fixture(Path(directory))
            ui=raw.linked_ui()
            leaf=next(t for t in ui.types if str(t.TypeName)=="SyntheticControl")
            parent=Row(TypeNamespace="System",TypeName="ValueType")
            tracker=Row(TypeNamespace="UnityEngine",TypeName="DrivenRectTransformTracker",
                        Extends=link("TypeRef",parent),FieldList=[],Flags=Row(
                            tdAutoLayout=False,tdExplicitLayout=False,tdSequentialLayout=True))
            size=Row(Parent=link("TypeDef",tracker),ClassSize=1,PackingSize=0)
            table=Row(TypeRef=Row(rows=[parent]),ClassLayout=Row(rows=[size]))
            ref=Row(TypeNamespace="UnityEngine",TypeName="DrivenRectTransformTracker")
            ui.refs.append(ref)
            prior=ui.scoped
            def scoped(ref_arg,module,label):
                if ref_arg is ref:
                    self.assertEqual((module,label),("UnityEngine.CoreModule",m.UI_TRACKER))
                    return table,tracker
                if ref_arg is parent:
                    self.assertEqual((module,label),("mscorlib","System.ValueType"))
                    return table,parent
                return prior(ref_arg,module,label)
            ui.scoped=scoped
            token=(len(ui.refs)<<2)|1
            leaf.FieldList[0].row.Signature=bytes([6,0x11,token])
            scope=(m.UNITY_UI+".dll","UnityEngine.UI","SyntheticControl")
            self.assertEqual(ui.value_shape(token),(1,1))
            self.assertEqual(ui.build(scope,(canon,))["reference_slot_shapes"],{})
            for wrong in (0,4):
                size.ClassSize=wrong
                with self.assertRaisesRegex(m.StageStorageError,"unverified_driven_rect_tracker_empty_size"):
                    ui.value_shape(token)

    def test_signed_ui_vertex_array_proves_one_reference_not_inline_stride(self):
        with tempfile.TemporaryDirectory() as directory:
            raw,canon,_,_,_,_,_=self.linked_fixture(Path(directory))
            ui=raw.linked_ui()
            leaf=next(t for t in ui.types if str(t.TypeName)=="SyntheticControl")
            parent=Row(TypeNamespace="System",TypeName="ValueType")
            vertex=Row(TypeNamespace="UnityEngine",TypeName="UIVertex",Extends=link("TypeRef",parent),
                       Flags=Row(tdAutoLayout=False,tdExplicitLayout=False,tdSequentialLayout=True))
            table=Row(TypeRef=Row(rows=[parent]))
            ref=Row(TypeNamespace="UnityEngine",TypeName="UIVertex")
            ui.refs.append(ref)
            before=ui.scoped
            def scoped(selected,module,name):
                if selected is ref:
                    self.assertEqual((module,name),("UnityEngine.TextRenderingModule",m.UI_VERTEX))
                    return table,vertex
                if selected is parent:
                    self.assertEqual((module,name),("mscorlib","System.ValueType"))
                    return table,parent
                return before(selected,module,name)
            ui.scoped=scoped
            token=(len(ui.refs)<<2)|1
            leaf.FieldList[0].row.Signature=bytes([6,0x1d,0x11,token])
            scope=(m.UNITY_UI+".dll","UnityEngine.UI","SyntheticControl")
            result=ui.build(scope,(canon,))
            self.assertEqual(result["reference_slot_shapes"]["0x04000001"],
                             {"shape":"szarray","raw_type_token":f"0x{0x01000000|(token>>2):08x}","width":4})
            vertex.Flags.tdExplicitLayout=True
            with self.assertRaisesRegex(m.StageStorageError,"unverified_ui_vertex_array"):
                ui.build(scope,(canon,))

    def test_pinned_closed_asset_loader_prefix_rejects_argument_and_member_drift(self):
        from unittest.mock import patch
        raw,canon,local,_=fixture()
        mono=local.Extends.row
        obj=Row(TypeNamespace="System",TypeName="Object")
        script=Row(TypeNamespace="UnityEngine",TypeName="ScriptableObject")
        tex=Row(TypeNamespace="UnityEngine",TypeName="Texture2D")
        raw.refs.extend([obj,script,tex])
        raw.ref_ids.update({id(x):i for i,x in enumerate(raw.refs,1)})
        def td(rid,name,parent,fields=()):
            node=Row(TypeNamespace="",TypeName=name,Extends=parent,Flags=copy.copy(local.Flags),
                     FieldList=[Row(row=f) for f in fields])
            while len(raw.types)<rid:
                raw.types.append(Row(TypeNamespace="",TypeName="Unrelated"))
            raw.types[rid-1]=node
            raw.type_ids[id(node)]=rid
            return node
        fields=[Row(Name=f"member{i}",Signature=bytes.fromhex(sig),
                    Flags=Row(fdStatic=False,fdLiteral=False,fdHasFieldRVA=False))
                for i,sig in enumerate(m.ASSET_LOADER_FIELDS)]
        raw.field_ids.update({id(x):0x1510+i for i,x in enumerate(fields)})
        base=td(0x3a4,"AssetLoader`1",link("TypeRef",mono),fields)
        container=td(0x3a5,"AssetContainer`1",link("TypeRef",obj))
        operation=td(0x3a6,"LoadOperation",link("TypeRef",obj))
        td(0x3a9,"AssetLocationDatabase",link("TypeRef",script))
        td(0x3b0,"RuntimeSceneAssetDatabase",link("TypeRef",script))
        spec=Row(Signature=bytes.fromhex("15128e90011d1211"))
        edge=link("TypeSpec",spec); edge.row_index=1
        td(0x3b3,"TextureLoader",edge)
        raw.tables.TypeSpec=Row(rows=[spec])
        raw.tables.NestedClass=Row(rows=[Row(NestedClass=link("TypeDef",x),EnclosingClass=link("TypeDef",base))
                                       for x in (container,operation)])
        raw.tables.GenericParam=Row(rows=[Row(Number=i,Owner=link("TypeDef",t))
                                         for t,n in ((base,1),(container,2),(operation,1)) for i in range(n)])
        raw.generic={id(x) for x in (base,container,operation)}
        prior=raw.scoped
        def scoped(x,module,name):
            if any(x is r for r in (obj,script,tex)):
                self.assertEqual(module,"mscorlib" if x is obj else "UnityEngine.CoreModule")
                self.assertEqual(name,x.TypeNamespace+"."+x.TypeName)
                return raw.tables,x
            return prior(x,module,name)
        raw.scoped=scoped
        raw.prove_engine_object=lambda table,t,module:self.assertIs(t,tex)
        raw.resolve_closed_container=lambda code,n:self.assertEqual((code,n),(0x25,2))
        scope=(m.ASSEMBLY,"","TextureLoader")
        with self.assertRaisesRegex(m.StageStorageError,"unverified_asset_loader_prefix"):
            raw.build(scope,(canon,))
        with patch.object(m,"ASSET_LOADER_GAME_SHA",raw.digest):
            out=raw.build(scope,(canon,))
            self.assertEqual(out["authoritative_component"]["instance_payload_bytes"],20)
            self.assertEqual(out["closed_asset_loader_prefix"]["fields"]["0x04001513"],
                             {"offset":12,"width":4,"reference":True})
            self.assertEqual(out["fields"],{})
            valid=spec.Signature
            spec.Signature=bytes.fromhex("15128e90011211")
            with self.assertRaisesRegex(m.StageStorageError,"unverified_asset_loader_prefix"):
                raw.build(scope,(canon,))
            spec.Signature=valid+b"\x00"
            with self.assertRaisesRegex(m.StageStorageError,"unverified_asset_loader_prefix"):
                raw.build(scope,(canon,))
            spec.Signature=spec.Signature[:-1]
            fields[-1].Signature=b"\x06\x05"
            with self.assertRaisesRegex(m.StageStorageError,"unverified_asset_loader_prefix"):
                raw.build(scope,(canon,))

    def test_atlas_requests_prove_nested_reference_and_reject_delegate_drift(self):
        from unittest.mock import patch
        raw,_,_,decl=fixture()
        raw.type_ids[id(decl)]=0x3b2
        decl.TypeName="SpriteAtlasLoader"
        action_ref=Row(TypeNamespace="UnityEngine.Events",TypeName="UnityAction`1")
        atlas=Row(TypeNamespace="UnityEngine.U2D",TypeName="SpriteAtlas")
        delegate=Row(TypeNamespace="System",TypeName="MulticastDelegate")
        raw.refs.extend([None]*(0x85>>2))
        raw.refs[(0x5d>>2)-1]=action_ref
        raw.refs[(0x85>>2)-1]=atlas
        invoke=Row(Name="Invoke",Flags=Row(mdStatic=False),ImplFlags=Row(miRuntime=True),
                   Rva=0,Signature=bytes.fromhex("2001011300"))
        target=Row(Flags=Row(tdSealed=True,tdAbstract=False,tdInterface=False),FieldList=[],
                   Extends=link("TypeRef",delegate),MethodList=[Row(row=invoke)])
        table=Row(TypeDef=Row(rows=[None]*0x1f5+[target]),TypeRef=Row(rows=[delegate]),
                  GenericParam=Row(rows=[Row(Number=0,Owner=link("TypeDef",target))]))
        def scoped(r,module,name):
            if r is action_ref:
                self.assertEqual((module,name),("UnityEngine.CoreModule","UnityEngine.Events.UnityAction`1"))
                return table,target
            if r is delegate:
                self.assertEqual((module,name),("mscorlib","System.MulticastDelegate"))
            else:
                self.assertIs(r,atlas)
                self.assertEqual((module,name),("UnityEngine.CoreModule","UnityEngine.U2D.SpriteAtlas"))
            return table,r
        raw.scoped=scoped
        raw.prove_engine_object=lambda t,r,mn:self.assertIs(r,atlas)
        c={}
        def container(code,n):
            c[code]=n
            return ("0x01000009","Dictionary") if code==0x25 else ("0x01000001","List")
        raw.resolve_closed_container=container
        sig=bytes.fromhex("06151225020e1512050115125d01128085")
        with patch.object(m,"ASSET_LOADER_GAME_SHA",raw.digest):
            self.assertEqual(raw.sprite_atlas_request_storage(decl,"0x0400156a",sig),
                             ("0x01000009","Dictionary"))
            self.assertEqual(c,{0x25:2,5:1})
            invoke.Signature=b"\x20\x00\x01"
            with self.assertRaisesRegex(m.StageStorageError,"unverified_sprite_atlas_request_storage"):
                raw.sprite_atlas_request_storage(decl,"0x0400156a",sig)
            action_ref.TypeNamespace,action_ref.TypeName="System","Action`1"
            self.assertEqual(raw.sprite_atlas_request_storage(decl,"0x0400156a",sig),
                             ("0x01000009","Dictionary"))
            self.assertEqual(c,{0x25:2,5:1,0x5d:1})


    def test_rewired_input_base_restores_prefix_only_with_exact_field_proof(self):
        from unittest.mock import patch
        raw,canon,local,child=fixture()
        root=local.Extends.row
        ref=Row(TypeNamespace="Rewired",TypeName="InputManager_Base",
                ResolutionScope=link("AssemblyRef",Row(Name="Rewired_Core")))
        raw.refs.append(ref)
        raw.ref_ids[id(ref)]=2
        child.Extends=link("TypeRef",ref)
        def f(name,sig):
            return Row(Name=name,Signature=bytes.fromhex(sig),Flags=Row(fdStatic=False,
                       fdLiteral=False,fdHasFieldRVA=False,fdRTSpecialName=True))
        basefields=[f("member",x) for x in m.REWIRED_INPUT_FIELDS]
        base=Row(Extends=link("TypeRef",root),Flags=copy.copy(local.Flags),
                 FieldList=[Row(row=x) for x in basefields])
        defs=[None]*0x279
        defs[0x207]=base
        fields=[None]*0xca9 + basefields
        refs=[root]
        for rid,ns,name,parent_ns,parent_name in (
                (0x198,"Rewired.Data","UserData","System","Object"),
                (0xcf,"Rewired.Data","ControllerDataFiles","UnityEngine","ScriptableObject"),
                (0x277,"Rewired.Platforms","EditorPlatform","System","Enum"),
                (0x276,"Rewired.Platforms","Platform","System","Enum"),
                (0x278,"Rewired.Platforms","WebplayerPlatform","System","Enum")):
            parent=Row(TypeNamespace=parent_ns,TypeName=parent_name)
            refs.append(parent)
            members=[]
            if parent_name=="Enum":
                members=[f("value__","0608")]
                fields.extend(members)
            defs[rid-1]=Row(TypeNamespace=ns,TypeName=name,Extends=link("TypeRef",parent),
                            Flags=copy.copy(local.Flags),FieldList=[Row(row=x) for x in members])
        table=Row(TypeDef=Row(rows=defs),TypeRef=Row(rows=refs),Field=Row(rows=fields))
        fixture_bytes=b"controlled rewired input image"
        image=Row(net=Row(mdtables=table),__data__=fixture_bytes)
        prior=raw.scoped
        def scoped(r,module,name):
            if r is ref:
                self.assertEqual((module,name),("Rewired_Core","Rewired.InputManager_Base"))
                return table,base
            if any(r is test for test in refs[1:]):
                self.assertEqual(name,r.TypeNamespace+"."+r.TypeName)
                self.assertEqual(module,"mscorlib" if r.TypeNamespace=="System" else "UnityEngine.CoreModule")
                return table,r
            return prior(r,module,name)
        raw.scoped=scoped
        raw.linked_image=lambda r,mn:image if r is ref.ResolutionScope.row and mn=="Rewired_Core" else None
        scope=(m.ASSEMBLY,"","FixtureSprite")
        with patch.object(m,"AUDITED_REWIRED_SHA",hashlib.sha256(fixture_bytes).hexdigest()):
            result=raw.build(scope,(canon,))
            prefix=result["linked_rewired_prefix"]
            self.assertEqual(prefix["instance_payload_bytes"],36)
            self.assertEqual(prefix["fields"]["0x04000cab"],{"width":4,"offset":4,"reference":True})
            self.assertEqual(prefix["fields"]["0x04000cb1"],{"width":4,"offset":20,"reference":False})
            self.assertEqual(result["fields"]["0x04000002"]["offset"],36)
            self.assertEqual(result["authoritative_component"]["instance_payload_bytes"],44)
            bad=defs[0x276-1].FieldList[0].row
            bad.Signature=b"\x06\x09"
            with self.assertRaisesRegex(m.StageStorageError,"unverified_rewired_input_prefix"):
                raw.build(scope,(canon,))
            bad.Signature=b"\x06\x08"
            basefields[1].Signature=b"\x06\x0e"
            with self.assertRaisesRegex(m.StageStorageError,"unverified_rewired_input_prefix"):
                raw.build(scope,(canon,))

    def test_exact_empty_rewired_base_never_contributes_foreign_offsets(self):
        from unittest.mock import patch
        raw,canon,local,child=fixture()
        root=local.Extends.row
        ref=Row(TypeNamespace="Rewired.Data",TypeName="UserDataStore",
                ResolutionScope=link("AssemblyRef",Row(Name="Rewired_Core")))
        raw.refs.append(ref)
        raw.ref_ids[id(ref)]=2
        child.Extends=link("TypeRef",ref)
        base=Row(Extends=link("TypeRef",root),Flags=copy.copy(local.Flags),FieldList=[])
        definitions=[None]*0x1ab
        definitions[-1]=base
        table=Row(TypeDef=Row(rows=definitions),TypeRef=Row(rows=[root]))
        fixture_bytes=b"controlled rewired image"
        image=Row(net=Row(mdtables=table),__data__=fixture_bytes)
        prior=raw.scoped
        def scoped(r,module,name):
            if r is ref:
                self.assertEqual((module,name),("Rewired_Core","Rewired.Data.UserDataStore"))
                return table,base
            return prior(r,module,name)
        raw.scoped=scoped
        raw.linked_image=lambda r,mn:image if r is ref.ResolutionScope.row and mn=="Rewired_Core" else None
        scope=(m.ASSEMBLY,"","FixtureSprite")
        with self.assertRaisesRegex(m.StageStorageError,"unverified_rewired_store_prefix"):
            raw.build(scope,(canon,))
        with patch.object(m,"AUDITED_REWIRED_SHA",hashlib.sha256(fixture_bytes).hexdigest()):
            result=raw.build(scope,(canon,))
            self.assertEqual(result["linked_rewired_prefix"]["instance_payload_bytes"],0)
            self.assertEqual(result["linked_rewired_prefix"]["typedef_token"],0x020001ab)
            self.assertEqual(result["authoritative_component"]["instance_payload_bytes"],8)
            self.assertEqual(result["fields"]["0x04000002"]["offset"],0)
            self.assertEqual(raw.resolve_reference(9),("0x01000002","Rewired.Data.UserDataStore"))
            base.FieldList=local.FieldList
            with self.assertRaisesRegex(m.StageStorageError,"unverified_rewired_store_prefix"):
                raw.build(scope,(canon,))
            base.FieldList=[]
            table.ClassLayout=Row(rows=[Row(Parent=link("TypeDef",base))])
            with self.assertRaisesRegex(m.StageStorageError,"unverified_rewired_store_prefix"):
                raw.build(scope,(canon,))

    def test_original_language_layout_group_scopes_the_embedded_reference(self):
        from unittest.mock import patch
        raw,canon,local,component=fixture()
        val=Row(TypeNamespace="System",TypeName="ValueType")
        enum=Row(TypeNamespace="System",TypeName="Enum")
        rect=Row(TypeNamespace="UnityEngine",TypeName="RectOffset")
        raw.refs.extend((val,enum))
        raw.refs.extend([None]*0x42)
        raw.refs[0x41]=rect
        raw.ref_ids.update({id(val):2,id(enum):3,id(rect):0x42})
        def fld(name,sig):
            return Row(Name=name,Signature=bytes.fromhex(sig),Flags=Row(fdStatic=False,fdLiteral=False,
                       fdHasFieldRVA=False,fdRTSpecialName=True,fdSpecialName=True))
        int_value=fld("value__","0608")
        enum_def=Row(TypeNamespace="",TypeName="Language",Extends=link("TypeRef",enum),
                     FieldList=[Row(row=int_value)])
        groupfields=[fld(f"field{i}",sig) for i,sig in enumerate(m.LOCAL_LANGUAGE_VALUES[0x915][1])]
        flags=copy.copy(local.Flags)
        flags.tdAutoLayout=False
        flags.tdSequentialLayout=True
        group=Row(TypeNamespace="",TypeName="LanguageLayoutGroup",Extends=link("TypeRef",val),
                  Flags=flags,FieldList=[Row(row=f) for f in groupfields])
        raw.types.extend(Row(TypeName="Unrelated",TypeNamespace="") for _ in range(0x919-len(raw.types)))
        raw.types[0x919-1]=enum_def
        raw.types[0x915-1]=group
        raw.type_ids.update({id(enum_def):0x919,id(group):0x915})
        raw.field_ids.update({id(f):0xf00+i for i,f in enumerate(groupfields)})
        prior=raw.scoped
        def scoped(r,module,name):
            if any(r is x for x in (val,enum)):
                self.assertEqual((module,name),("mscorlib","System."+r.TypeName))
                return raw.tables,r
            return prior(r,module,name)
        raw.scoped=scoped
        raw.resolve_reference=lambda coded:("0x01000042","UnityEngine.RectOffset") if coded==0x109 else None
        first=component.FieldList[0].row
        first.Signature=bytes.fromhex("0611a454")
        key=(m.ASSEMBLY,"","FixtureSprite")
        with self.assertRaisesRegex(m.StageStorageError,"unverified_language_value_layout"):
            raw.build(key,(canon,))
        with patch.object(m,"ASSET_LOADER_GAME_SHA",raw.digest):
            out=raw.build(key,(canon,))
            shape=out["reference_slot_shapes"]["0x04000002"]
            self.assertEqual((shape["width"],shape["embedded_offsets"]),(20,[8]))
            self.assertEqual(out["fields"]["0x04000003"]["offset"],24)
            groupfields[2].Signature=b"\x06\x0e"
            with self.assertRaisesRegex(m.StageStorageError,"unverified_language_value_layout"):
                raw.build(key,(canon,))

    def test_pointer_input_prefix_layout_distinguishes_scoped_refs_from_runtime(self):
        from unittest.mock import patch
        raw,_,local,_=fixture()
        raw.assembly=m.UNITY_UI+".dll"
        root=local.Extends.row
        value=Row(TypeNamespace="System",TypeName="ValueType")
        raw.ref_ids[id(value)]=2
        def td(name,extends):
            ns,short=name.rsplit(".",1)
            return Row(TypeNamespace=ns,TypeName=short,Extends=extends,Flags=copy.copy(local.Flags),FieldList=[])
        ui=td(m.UI_BEHAVIOUR,link("TypeRef",root))
        base=td(m.UI_BASE_INPUT,link("TypeDef",ui))
        pointer=td(m.UI_POINTER_INPUT,link("TypeDef",base))
        ray=td("UnityEngine.EventSystems.RaycastResult",link("TypeRef",value))
        ray.Flags.tdSequentialLayout=True
        for rid,obj in ((0x1e,ray),(0x27,base),(0x28,pointer),(0x30,ui)):
            raw.types[rid-1]=obj
            raw.type_ids[id(obj)]=rid
        for obj,(_,start,sigs) in zip((base,pointer),m.UI_INPUT_MODULE_FIELDS):
            for i,sig in enumerate(sigs):
                f=Row(Name=f"field{i}",Signature=bytes.fromhex(sig),
                      Flags=Row(fdStatic=False,fdLiteral=False,fdHasFieldRVA=False))
                obj.FieldList.append(Row(row=f))
                raw.field_ids[id(f)]=start+i
        containers={}
        def container(code,n):
            containers[code]=n
        raw.resolve_closed_container=container
        by_code={0x80:"UnityEngine.EventSystems.AxisEventData",0x54:"UnityEngine.EventSystems.EventSystem",
                 0x88:"UnityEngine.EventSystems.BaseEventData",0x98:"UnityEngine.EventSystems.BaseInput",
                 0x8c:"UnityEngine.EventSystems.PointerEventData",0xa8:"MouseState"}
        raw.resolve_reference=lambda x:("0x02000000",by_code[x])
        prior=raw.scoped
        def scoped(r,module,name):
            if r is value:
                self.assertEqual((module,name),("mscorlib","System.ValueType"))
                return raw.tables,r
            return prior(r,module,name)
        raw.scoped=scoped
        with self.assertRaisesRegex(m.StageStorageError,"unverified_ui_pointer_input_prefix"):
            raw.ui_pointer_input_prefix(pointer)
        with patch.object(m,"AUDITED_UI_SHA",raw.digest):
            proof=raw.ui_pointer_input_prefix(pointer)
            self.assertFalse(proof["covers_runtime_instantiation"])
            self.assertEqual(proof["object_sizes"],{"0x02000027":24,"0x02000028":32})
            self.assertEqual(containers,{5:1,0x1d:2})
            self.assertEqual(proof["scoped_input_fields"]["0x04000087"]["offset"],24)
            pointer.FieldList[0].row.Signature=b"\x06\x0e"
            with self.assertRaisesRegex(m.StageStorageError,"unverified_ui_pointer_input_prefix"):
                raw.ui_pointer_input_prefix(pointer)

    def test_game_inherits_authentic_ui_prefix_without_reusing_foreign_tokens(self):
        with tempfile.TemporaryDirectory() as directory:
            raw,canon,child,unused,_,foreign_leaf,_=self.linked_fixture(Path(directory))
            foreign_leaf.Flags=copy.copy(foreign_leaf.Flags)
            foreign_leaf.Flags.tdAbstract=True
            ref=Row(TypeNamespace="UnityEngine.UI",TypeName="SyntheticControl",
                    ResolutionScope=unused.ResolutionScope)
            raw.refs.append(ref)
            raw.ref_ids[id(ref)]=3
            child.Extends=link("TypeRef",ref)
            result=raw.build((m.ASSEMBLY,"","FixtureSprite"),(canon,))
            base=result["linked_ui_prefix"]
            self.assertTrue(base["external_prefix_only"])
            self.assertEqual(base["authoritative_component"]["assembly"],m.UNITY_UI+".dll")
            self.assertEqual(base["authoritative_component"]["instance_payload_bytes"],4)
            self.assertEqual(set(result["fields"]),{"0x04000002","0x04000003"})
            self.assertEqual(result["fields"]["0x04000002"]["offset"],4)
            self.assertEqual(result["authoritative_component"]["instance_payload_bytes"],12)
            with self.assertRaisesRegex(m.StageStorageError,"unverified_concrete_script"):
                raw.linked_ui().build((m.UNITY_UI+".dll","UnityEngine.UI","SyntheticControl"),(canon,))
            foreign_leaf.FieldList[0].row.Signature=b"\x06\x0d"
            with self.assertRaisesRegex(m.StageStorageError,"unsupported_field_storage"):
                raw.build((m.ASSEMBLY,"","FixtureSprite"),(canon,))

    def test_measured_release_tracker_does_not_advance_next_field(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            raw,canon,_,_,_,_,_=self.linked_fixture(root)
            ui=raw.linked_ui()
            leaf=next(t for t in ui.types if str(t.TypeName)=="SyntheticControl")
            parent=Row(TypeNamespace="System",TypeName="ValueType")
            tracker=Row(TypeNamespace="UnityEngine",TypeName="DrivenRectTransformTracker",
                        Extends=link("TypeRef",parent),FieldList=[],Flags=Row(
                            tdAutoLayout=False,tdExplicitLayout=False,tdSequentialLayout=True))
            prior_table=ui.md.load(root/"UnityEngine.CoreModule.dll").net.mdtables
            table=Row(TypeRef=Row(rows=[parent]),Assembly=prior_table.Assembly,TypeDef=prior_table.TypeDef)
            core=Row(net=Row(mdtables=table),__data__=b"measured empty SDK test fixture")
            ref=Row(TypeNamespace="UnityEngine",TypeName="DrivenRectTransformTracker")
            ui.refs.append(ref)
            prev,load=ui.scoped,ui.md.load
            ui.md.load=lambda path:core if path.name=="UnityEngine.CoreModule.dll" else load(path)
            def scoped(item,module,name):
                if item is ref:
                    self.assertEqual((module,name),("UnityEngine.CoreModule",m.UI_TRACKER))
                    return table,tracker
                if item is parent:
                    self.assertEqual((module,name),("mscorlib","System.ValueType"))
                    return table,parent
                return prev(item,module,name)
            ui.scoped=scoped
            token=(len(ui.refs)<<2)|1
            leaf.FieldList[0].row.Signature=bytes([6,0x11,token])
            follower=Row(Name="follower",Signature=b"\x06\x08",Flags=Row(
                fdStatic=False,fdLiteral=False,fdHasFieldRVA=False))
            leaf.FieldList.append(Row(row=follower))
            ui.field_ids[id(follower)]=2
            key=(m.UNITY_UI+".dll","UnityEngine.UI","SyntheticControl")
            with patch.object(m,"MEASURED_TRACKER_ZERO_SHA",hashlib.sha256(core.__data__).hexdigest()):
                result=ui.build(key,(canon,))
                self.assertEqual(result["fields"]["0x04000002"]["offset"],0)
                self.assertEqual(result["authoritative_component"]["instance_payload_bytes"],4)
                self.assertEqual(result["reference_slot_shapes"],{})
                core.__data__=b"changed"
                with self.assertRaisesRegex(m.StageStorageError,"unverified_driven_rect_tracker_empty_size"):
                    ui.build(key,(canon,))

    def test_sprite_state_records_exact_embedded_reference_words(self):
        with tempfile.TemporaryDirectory() as directory:
            raw,canon,_,_,_,_,_=self.linked_fixture(Path(directory))
            ui=raw.linked_ui()
            leaf=next(t for t in ui.types if str(t.TypeName)=="SyntheticControl")
            parent=Row(TypeNamespace="System",TypeName="ValueType")
            sprite=Row(TypeNamespace="UnityEngine",TypeName="Sprite")
            ui.refs.extend((parent,sprite))
            ui.ref_ids.update({id(parent):len(ui.refs)-1,id(sprite):len(ui.refs)})
            signature=bytes([6,0x12,(len(ui.refs)<<2)|1])
            fields=[Row(Name="m_"+n+"Sprite",Signature=signature,Flags=Row(
                fdStatic=False,fdLiteral=False,fdHasFieldRVA=False)) for n in ("Highlighted","Pressed","Disabled")]
            state=Row(TypeNamespace="UnityEngine.UI",TypeName="SpriteState",Extends=link("TypeRef",parent),
                      Flags=Row(tdInterface=False,tdSequentialLayout=True,tdExplicitLayout=False,tdAutoLayout=False),
                      FieldList=[Row(row=f) for f in fields])
            ui.types.append(state)
            ui.type_ids[id(state)]=len(ui.types)
            ui.field_ids.update({id(f):i for i,f in enumerate(fields,2)})
            prev=ui.scoped
            ui.scoped=lambda ref,module,name:(ui.tables,ref) if ref is parent else prev(ref,module,name)
            ui.resolve_reference=lambda coded:(f"0x{0x01000000|(coded>>2):08x}",m.type_name(sprite))
            token=len(ui.types)<<2
            leaf.FieldList[0].row.Signature=bytes([6,0x11,0x80|(token>>8),token&255])
            result=ui.build((m.UNITY_UI+".dll","UnityEngine.UI","SyntheticControl"),(canon,))
            expected={"shape":"embedded_ref_value","raw_type_token":f"0x{0x02000000|len(ui.types):08x}",
                      "width":12,"embedded_offsets":[0,4,8]}
            self.assertEqual(result["reference_slot_shapes"]["0x04000001"],expected)
            self.assertEqual(result["authoritative_component"]["instance_payload_bytes"],12)
            fields[1].Name="UnverifiedAlternate"
            with self.assertRaisesRegex(m.StageStorageError,"unverified_ui_embedded_value"):
                ui.value_shape(token)

    def test_navigation_accepts_only_own_enum_and_four_exact_selectables(self):
        with tempfile.TemporaryDirectory() as directory:
            raw,canon,_,_,_,_,_=self.linked_fixture(Path(directory))
            ui=raw.linked_ui()
            leaf=next(t for t in ui.types if str(t.TypeName)=="SyntheticControl")
            value_type=Row(TypeNamespace="System",TypeName="ValueType")
            enum_type=Row(TypeNamespace="System",TypeName="Enum")
            ui.refs.extend((value_type,enum_type))
            ui.ref_ids.update({id(value_type):len(ui.refs)-1,id(enum_type):len(ui.refs)})
            def declare(namespace,name,parent):
                row=Row(TypeNamespace=namespace,TypeName=name,Extends=parent,
                        Flags=Row(tdInterface=False,tdSequentialLayout=True,tdExplicitLayout=False,tdAutoLayout=False),
                        FieldList=[])
                ui.types.append(row)
                ui.type_ids[id(row)]=len(ui.types)
                return row
            nav=declare("UnityEngine.UI","Navigation",link("TypeRef",value_type))
            mode=declare("","Mode",link("TypeRef",enum_type))
            selectable=declare("UnityEngine.UI","Selectable",None)
            ui.tables.NestedClass=Row(rows=[Row(NestedClass=link("TypeDef",mode),EnclosingClass=link("TypeDef",nav))])
            def field(name,signature,enum=False):
                row=Row(Name=name,Signature=signature,Flags=Row(fdStatic=False,fdLiteral=False,fdHasFieldRVA=False,
                        fdRTSpecialName=enum,fdSpecialName=enum))
                ui.field_ids[id(row)]=len(ui.field_ids)+1
                return Row(row=row)
            def sig(kind,cls):
                code=ui.type_ids[id(cls)]<<2
                return bytes([6,kind,0x80|(code>>8),code&255])
            mode.FieldList=[field("value__",b"\x06\x08",True)]
            nav.FieldList=[field("m_Mode",sig(0x11,mode))]+[
                field("m_SelectOn"+dir,sig(0x12,selectable)) for dir in ("Up","Down","Left","Right")]
            before=ui.scoped
            def scoped(ref,module,name):
                if ref is value_type or ref is enum_type:
                    self.assertEqual((module,name),("mscorlib",m.type_name(ref)))
                    return ui.tables,ref
                return before(ref,module,name)
            ui.scoped=scoped
            leaf.FieldList[0].row.Signature=sig(0x11,nav)
            key=(m.UNITY_UI+".dll","UnityEngine.UI","SyntheticControl")
            result=ui.build(key,(canon,))
            self.assertEqual(result["reference_slot_shapes"]["0x04000001"]["embedded_offsets"],[4,8,12,16])
            self.assertEqual(result["authoritative_component"]["instance_payload_bytes"],20)
            ui.tables.NestedClass.rows[0].EnclosingClass.row=selectable
            with self.assertRaisesRegex(m.StageStorageError,"unverified_ui_embedded_value"):
                ui.build(key,(canon,))
