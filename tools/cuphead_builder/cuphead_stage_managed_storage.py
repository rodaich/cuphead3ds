"""Private level12 MonoScript ARM32 payload layouts; no CLR behavior or admission."""
from collections import Counter
from dataclasses import dataclass, field
import hashlib
import re
import sys

try:
    from .cuphead_collision_layout import Metadata, blob, identity, rows, table_name, type_name
    from .cuphead_playerinput_layout import ASSEMBLY, BASE, coded_index
except ImportError:
    from cuphead_collision_layout import Metadata, blob, identity, rows, table_name, type_name
    from cuphead_playerinput_layout import ASSEMBLY, BASE, coded_index

UNITY_UI="UnityEngine.UI"
UI_BEHAVIOUR="UnityEngine.EventSystems.UIBehaviour"
UI_POINTER_INPUT="UnityEngine.EventSystems.PointerInputModule"
UI_BASE_INPUT="UnityEngine.EventSystems.BaseInputModule"
AUDITED_UI_SHA="d6925513e19634dd3872abe83367690b87d64bee00cf2ef3e197dced056f7312"
UI_INPUT_MODULE_FIELDS=(
    (0x27,0x7d,("06151205011178","06128080","061254","06128088","06128098","06128098")),
    (0x28,0x87,("0615121d020812808c","061280a8")),
)
REWIRED="Rewired_Core"
REWIRED_EMPTY_STORE="Rewired.Data.UserDataStore"
REWIRED_EMPTY_STORE_RID=0x1ab
REWIRED_INPUT_BASE="Rewired.InputManager_Base"
REWIRED_INPUT_BASE_RID=0x208
REWIRED_INPUT_FIELDS=("0602","06128660","0612833c","0602","0602","0602",
                      "061189dc","061189d8","061189e0","0602","0608")
REWIRED_INPUT_FIELD_SIZES=(1,4,4,1,1,1,4,4,4,1,4)
AUDITED_REWIRED_SHA="85bc58b11e3f1bb160ecd9ef51ede81b3e81c293a78625e7dca0ad1da9a25602"
STRONG_MONO=bytes.fromhex("b77a5c561934e089")
ENGINE_VALUE_FIELDS={
    "UnityEngine.Vector2":("x","y"),"UnityEngine.Vector3":("x","y","z"),
    "UnityEngine.Vector4":("x","y","z","w"),"UnityEngine.Quaternion":("x","y","z","w"),
    "UnityEngine.Color":("r","g","b","a"),
    "UnityEngine.Rect":("m_XMin","m_YMin","m_Width","m_Height"),
    "UnityEngine.Matrix4x4":tuple(f"m{row}{column}" for column in range(4) for row in range(4)),
}
# The exact private linked TypeDef, not this name list, proves width and type.
TEXT_ENUM_MODULES={"UnityEngine.CoreModule","UnityEngine.TextRenderingModule"}
ENGINE_I32_ENUMS={
    "UnityEngine.TextAnchor":TEXT_ENUM_MODULES,
    "UnityEngine.FontStyle":TEXT_ENUM_MODULES,
    "UnityEngine.HorizontalWrapMode":TEXT_ENUM_MODULES,
    "UnityEngine.VerticalWrapMode":TEXT_ENUM_MODULES,
    "UnityEngine.DrivenTransformProperties":{"UnityEngine.CoreModule"},
    "UnityEngine.RenderMode":{"UnityEngine.CoreModule","UnityEngine.UIModule"},
}
ENGINE_REF_SCOPES={
    "UnityEngine.MonoBehaviour":"UnityEngine.CoreModule",
    "UnityEngine.GameObject":"UnityEngine.CoreModule",
    "UnityEngine.Transform":"UnityEngine.CoreModule",
    "UnityEngine.RectTransform":"UnityEngine.CoreModule",
    "UnityEngine.SpriteRenderer":"UnityEngine.CoreModule",
    "UnityEngine.Sprite":"UnityEngine.CoreModule",
    "UnityEngine.Camera":"UnityEngine.CoreModule",
    "UnityEngine.Material":"UnityEngine.CoreModule",
    "UnityEngine.Coroutine":"UnityEngine.CoreModule",
    "UnityEngine.Animator":"UnityEngine.AnimationModule",
    "UnityEngine.Rigidbody":"UnityEngine.PhysicsModule",
    "UnityEngine.Rigidbody2D":"UnityEngine.Physics2DModule",
    "UnityEngine.Collider2D":"UnityEngine.Physics2DModule",
    "UnityEngine.CircleCollider2D":"UnityEngine.Physics2DModule",
    "UnityEngine.BoxCollider2D":"UnityEngine.Physics2DModule",
    "UnityEngine.AudioSource":"UnityEngine.AudioModule",
}
# This verifies reference storage, not engine methods or wrapper behavior.
ENGINE_OBJECT_IMAGE_SCOPES=frozenset(ENGINE_REF_SCOPES.values())|frozenset({
    "UnityEngine.DirectorModule","UnityEngine.ParticleSystemModule","UnityEngine.UI",
    "UnityEngine.UIModule","UnityEngine.TilemapModule","UnityEngine.TextRenderingModule",
})
PLAIN_ENGINE_REF_SCOPES={
    "UnityEngine.RectOffset":"UnityEngine.CoreModule",
    "UnityEngine.AnimationCurve":"UnityEngine.CoreModule",
    "UnityEngine.Gradient":"UnityEngine.CoreModule",
    "UnityEngine.TextGenerator":"UnityEngine.TextRenderingModule",
}
TWEEN_RUNNER="UnityEngine.UI.CoroutineTween.TweenRunner`1"
TWEEN_INTERFACE="UnityEngine.UI.CoroutineTween.ITweenValue"
TWEEN_VALUES={"UnityEngine.UI.CoroutineTween.ColorTween","UnityEngine.UI.CoroutineTween.FloatTween"}
UI_TRACKER="UnityEngine.DrivenRectTransformTracker"
# Cuphead's own Mono measured zero unboxed bytes and unit alignment for
# this exact fieldless CoreModule TypeDef. Windows original CI 48825112743,
# job 150124108599. This does not assert empty-struct ABI for other images.
MEASURED_TRACKER_ZERO_SHA="74ea5610dc37d0d5e9cb92a5a7e40e16faa4e5eef5c590e9c1c87c56f14d9b31"
UI_NAVIGATION="UnityEngine.UI.Navigation"
UI_SPRITE_STATE="UnityEngine.UI.SpriteState"
UI_EMBEDDED_REFS={UI_NAVIGATION:(4,8,12,16),UI_SPRITE_STATE:(0,4,8)}
UI_VERTEX="UnityEngine.UIVertex"
UI_EVENT_ARGS={
    ("UnityEngine.UI.MaskableGraphic","CullStateChangedEvent"):0x02,
    ("UnityEngine.UI.Toggle","ToggleEvent"):0x02,
    ("UnityEngine.UI.Slider","SliderEvent"):0x0c,
    ("UnityEngine.UI.Scrollbar","ScrollEvent"):0x0c,
    ("UnityEngine.UI.Dropdown","DropdownEvent"):0x08,
}
CLR_REFERENCE_TYPES={"System.Object","System.Action","System.Collections.IEnumerator"}
CLR_CONTAINER_ARITIES={"System.Collections.Generic.List`1":1,
                       "System.Collections.Generic.Dictionary`2":2}
# Exact declarations in the audited Unity/Mono profile. These prove a
# field's reference width only, never delegate or collection execution.
MONO_CLOSED_DELEGATES={
    "System.Action`1":("mscorlib",0x6e4,1,b"\x20\x01\x01\x13\x00"),
    "System.Action`2":("System.Core",0x5c,2,b"\x20\x02\x01\x13\x00\x13\x01"),
    "System.Func`1":("System.Core",0x5f,1,b"\x20\x00\x13\x00"),
    "System.Func`2":("System.Core",0x60,2,b"\x20\x01\x13\x01\x13\x00"),
}
MONO_HASHSET="System.Collections.Generic.HashSet`1"
ASSET_LOADER_GAME_SHA="d0eafb33fedb0eedcd5eda6d2423cc7b9fcb2e60c40e92814a0ff785e2d9cbed"
ASSET_LOADER_LEAVES={
    0x3af:("MusicLoader","UnityEngine.AudioModule","UnityEngine.AudioClip"),
    0x3b2:("SpriteAtlasLoader","UnityEngine.CoreModule","UnityEngine.U2D.SpriteAtlas"),
    0x3b3:("TextureLoader","UnityEngine.CoreModule","UnityEngine.Texture2D"),
}
ASSET_LOADER_FIELDS=("06128ec0","06128ea4","06151225020e15128e98011300",
                     "06151225020e15128e940213001300","0602")
LOCAL_LANGUAGE_VALUES={
    0x911:("LanguageFont",("0611a464","0602","060c","060c","060c","0602","060c","0602")),
    0x913:("LanguageLayout",("0611a464","0602","061121","0602","060c","0602","060c")),
    0x915:("LanguageLayoutGroup",("0611a464","0602","06128109","0602","060c")),
}
LOCAL_LANGUAGE_REFS={"LanguageLayoutGroup":(8,)}
TMP_TAG_STACK=0xc94
TMP_MATERIAL_REFERENCE=0xc67
SCALARS={2:1,3:2,4:1,5:1,6:2,7:2,8:4,9:4,12:4}


class StageStorageError(ValueError):
    """Fixed public label with optional private field/TypeRef provenance."""
    def __init__(self,label):
        super().__init__(label)
        self.private={}


def need(ok,label):
    if not ok:
        raise StageStorageError(label)


def token(value):
    return f"0x{value:08x}"


def parent_type_name(row):
    # Extends is a TypeDefOrRef coded index. A TypeSpec contains only a
    # signature; reading it as a named row aborts the entire inventory.
    parent=getattr(row,"Extends",None)
    target=getattr(parent,"row",None)
    if target is None:
        need(parent is None or getattr(parent,"row_index",None)==0,
             "unresolved_reference_base")
        return None
    need(table_name(parent) in ("TypeDef","TypeRef"),"unsupported_reference_base_shape")
    need(hasattr(target,"TypeNamespace") and hasattr(target,"TypeName"),
         "unresolved_reference_base")
    return type_name(target)


class RawStorage:
    """Authenticate metadata once, then prove the subset reached from source."""
    def __init__(self,md,digest,*,image=None):
        self.md=md
        self.assembly=ASSEMBLY if image is None else UNITY_UI+".dll"
        image=md.game if image is None else image
        self.tables=image.net.mdtables
        self.types=rows(self.tables,"TypeDef")
        self.refs=rows(self.tables,"TypeRef")
        self.fields=rows(self.tables,"Field")
        self.digest=digest
        game=rows(self.tables,"Assembly")
        need(type(digest) is str and re.fullmatch(r"[a-f0-9]{64}",digest)
             and hashlib.sha256(bytes(image.__data__)).hexdigest()==digest
             and len(game)==1 and str(game[0].Name)==self.assembly[:-4],"wrong_game_image")
        self.type_ids={id(row):i for i,row in enumerate(self.types,1)}
        self.ref_ids={id(row):i for i,row in enumerate(self.refs,1)}
        self.field_ids={id(row):i for i,row in enumerate(self.fields,1)}
        self.generic={id(g.Owner.row) for g in rows(self.tables,"GenericParam")}
        self.nested={id(n.NestedClass.row) for n in rows(self.tables,"NestedClass")}
        self.explicit={id(n.Parent.row) for n in rows(self.tables,"ClassLayout")}
        self.explicit_fields={id(n.Field.row) for n in rows(self.tables,"FieldLayout")}
        self.external_cache={}
        self.engine_object_cache=set()
        need(len(self.type_ids)==len(self.types) and len(self.field_ids)==len(self.fields),
             "duplicate_metadata_rows")

    def row(self,coded):
        rid,kind=coded>>2,coded&3
        need(kind in (0,1),"unsupported_reference_token_kind")
        source=self.refs if kind else self.types
        need(0<rid<=len(source),"unsupported_reference_token_range")
        return source[rid-1],kind,token((0x01000000 if kind else 0x02000000)|rid)

    def scoped(self,ref,module,expected_name):
        key=(id(ref),module,expected_name)
        if key in self.external_cache:
            return self.external_cache[key]
        scope=ref.ResolutionScope
        kind=table_name(scope)
        need(kind=="AssemblyRef" and scope.row is not None,
             "unexpected_nested_reference_scope" if kind=="TypeRef" else "unsupported_direct_reference_scope_kind")
        actual_name=type_name(ref)
        if actual_name!=expected_name:
            exc=StageStorageError("declared_reference_name_mismatch")
            frame=getattr(sys,"_getframe",None)
            exc.private.update(scope_expected=expected_name,scope_actual=actual_name,scope_module=module,
                               scope_proof=frame(1).f_code.co_name if frame is not None else "")
            raise exc
        declared=str(scope.row.Name)
        declared_ref=scope.row
        if declared=="UnityEngine" and module in ENGINE_OBJECT_IMAGE_SCOPES:
            declared_ref=self.engine_forwarder(ref,expected_name)
            declared=str(declared_ref.Name)
        need(declared==module,"declared_reference_module_mismatch")
        table=self.linked_image(declared_ref,module).net.mdtables
        nested={id(n.NestedClass.row) for n in rows(table,"NestedClass")}
        targets=[r for r in rows(table,"TypeDef") if type_name(r)==expected_name and id(r) not in nested]
        need(len(targets)==1,"linked_reference_typedef_not_unique")
        self.external_cache[key]=(table,targets[0])
        return self.external_cache[key]

    def engine_forwarder(self,ref,expected_name):
        # Older managed plugins can reference the UnityEngine facade. Use the
        # original ExportedType AssemblyRef edge, not a type-name fallback.
        scope=ref.ResolutionScope
        need(table_name(scope)=="AssemblyRef" and scope.row is not None
             and str(scope.row.Name)=="UnityEngine" and type_name(ref)==expected_name,
             "unverified_engine_forwarder")
        table=self.linked_image(scope.row,"UnityEngine").net.mdtables
        need(not any(type_name(r)==expected_name for r in rows(table,"TypeDef")),
             "unverified_engine_forwarder")
        exports=[r for r in rows(table,"ExportedType") if type_name(r)==expected_name]
        need(len(exports)==1 and exports[0].Flags.tdForwarder,"unverified_engine_forwarder")
        impl=exports[0].Implementation
        need(table_name(impl)=="AssemblyRef" and impl.row is not None
             and any(r is impl.row for r in rows(table,"AssemblyRef"))
             and str(impl.row.Name) in ENGINE_OBJECT_IMAGE_SCOPES,"unverified_engine_forwarder")
        return impl.row

    def linked_image(self,assembly_ref,module):
        need(type(module) is str and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*",module)
             and ".." not in module,"invalid_linked_assembly_name")
        expected=identity(assembly_ref)
        need(expected[0]==module,"declared_reference_module_mismatch")
        if module in ("mscorlib","System.Core"):
            need(expected[-1]==STRONG_MONO,"unsigned_clr_scope")
        path=self.md.directory/(module+".dll")
        need(path.is_file() and not path.is_symlink(),"linked_reference_image_unavailable")
        try:
            image=self.md.load(path)
        except (OSError,ValueError):
            raise StageStorageError("linked_reference_metadata_unavailable") from None
        assemblies=rows(image.net.mdtables,"Assembly")
        need(len(assemblies)==1 and identity(assemblies[0])==expected,"linked_reference_identity_mismatch")
        return image

    def linked_ui(self):
        # Authenticate the loaded image through the game's AssemblyRef,
        # not the similarly named MonoScript asset record or filesystem alone.
        need(self.assembly==ASSEMBLY,"linked_ui_wrong_origin")
        refs=[r for r in rows(self.tables,"AssemblyRef") if str(r.Name)==UNITY_UI]
        need(len(refs)==1,"linked_ui_reference_unverified")
        image=self.linked_image(refs[0],UNITY_UI)
        return RawStorage(self.md,hashlib.sha256(bytes(image.__data__)).hexdigest(),image=image)

    def linked_ui_prefix(self,ref,canonical):
        name=type_name(ref)
        namespace=str(ref.TypeNamespace or "")
        need(namespace in ("UnityEngine.UI","UnityEngine.EventSystems"),
             "unverified_component_inheritance")
        table,target=self.scoped(ref,UNITY_UI,name)
        linked=self.linked_ui()
        need(table is linked.tables and id(target) in linked.type_ids,"linked_ui_prefix_image_mismatch")
        if name==UI_POINTER_INPUT:
            return linked.ui_pointer_input_prefix(target)
        proof=linked.build((UNITY_UI+".dll",namespace,str(ref.TypeName)),canonical,_prefix=True)
        abi=proof["authoritative_component"]
        need(abi["typedef_token"]==(0x02000000|linked.type_ids[id(target)]) and
             abi["assembly_sha256"]==linked.digest,"linked_ui_prefix_identity_mismatch")
        # Preserve the fully image-scoped base proof separately. Never merge
        # foreign numeric TypeDef or Field RIDs into a game image dictionary.
        return proof

    def ui_pointer_input_prefix(self,target):
        """Proof of original UI input-module fields, not input/UI dispatch."""
        label="unverified_ui_pointer_input_prefix"
        need(self.assembly==UNITY_UI+".dll" and self.digest==AUDITED_UI_SHA and
             len(self.types)>=0x2a and self.types[0x27] is target,label)
        base=self.types[0x26]
        ui=getattr(base.Extends,"row",None)
        need(type_name(target)==UI_POINTER_INPUT and type_name(base)==UI_BASE_INPUT and
             table_name(target.Extends)=="TypeDef" and target.Extends.row is base and
             table_name(base.Extends)=="TypeDef" and id(ui) in self.type_ids and type_name(ui)==UI_BEHAVIOUR,label)
        for cls in (target,base,ui):
            flags=cls.Flags
            need(flags.tdAutoLayout and not flags.tdSequentialLayout and not flags.tdExplicitLayout and
                 not flags.tdInterface and id(cls) not in self.generic and id(cls) not in self.explicit,label)
        need(not list(self.row_fields(ui)) and table_name(ui.Extends)=="TypeRef" and
             id(ui.Extends.row) in self.ref_ids,label)
        self.scoped(ui.Extends.row,"UnityEngine.CoreModule","UnityEngine.MonoBehaviour")
        self.resolve_closed_container(5,1)
        self.resolve_closed_container(0x1d,2)
        raycast,external,_=self.row(0x78)
        parent=raycast.Extends
        need(not external and self.type_ids.get(id(raycast))==0x1e and
             type_name(raycast)=="UnityEngine.EventSystems.RaycastResult" and
             raycast.Flags.tdSequentialLayout and not raycast.Flags.tdInterface and
             table_name(parent)=="TypeRef" and id(parent.row) in self.ref_ids,label)
        self.scoped(parent.row,"mscorlib","System.ValueType")
        for code,expected in ((0x8080,"UnityEngine.EventSystems.AxisEventData"),
                (0x54,"UnityEngine.EventSystems.EventSystem"),(0x8088,"UnityEngine.EventSystems.BaseEventData"),
                (0x8098,"UnityEngine.EventSystems.BaseInput"),(0x808c,"UnityEngine.EventSystems.PointerEventData"),
                (0x80a8,"MouseState")):
            # These are the two-byte encoded TypeDefOrRef indexes in the
            # pinned field signatures; drop the compression marker.
            tok,name=self.resolve_reference(code&0x3fff)
            need(tok.startswith("0x02") and name==expected,label)
        owners={}
        fields={}
        offset=0
        for rid,start,sigs in UI_INPUT_MODULE_FIELDS:
            members=list(self.row_fields(self.types[rid-1]))
            need(len(members)==len(sigs),label)
            for i,(member,expected) in enumerate(zip(members,sigs)):
                key,name,sig=member
                need(key==token(0x04000000|start+i) and sig.hex()==expected,label)
                fields[key]={"name":name,"offset":offset,"width":4,"reference":True}
                offset+=4
            owners[token(0x02000000|rid)]=offset
        return {"external_prefix_only":True,"covers_runtime_instantiation":False,
                "object_sizes":owners,"scoped_input_fields":fields,
                "authoritative_component":{"assembly":self.assembly,"assembly_sha256":self.digest,
                    "typedef_token":0x02000028,"instance_payload_bytes":offset}}

    def asset_loader_prefix(self,leaf):
        """Storage for exact closed loader parents; not loader execution."""
        label="unverified_asset_loader_prefix"
        leaf_id=self.type_ids.get(id(leaf))
        leaf_name,module,arg_name=ASSET_LOADER_LEAVES[leaf_id]
        specs=rows(self.tables,"TypeSpec")
        edge=leaf.Extends
        need(self.digest==ASSET_LOADER_GAME_SHA and type_name(leaf)==leaf_name and
             type(edge.row_index) is int and 1<=edge.row_index<=len(specs) and
             specs[edge.row_index-1] is edge.row,label)
        sig=blob(edge.row.Signature)
        need(sig[:2]==b"\x15\x12",label)
        try:
            base_code,at=coded_index(sig,2)
            count,at=coded_index(sig,at)
            need(base_code==0x3a4<<2 and count==1,label)
            # Original TextureLoader.loadAssetSynchronous returns
            # Texture2D[], whereas MusicLoader and SpriteAtlasLoader return
            # individual reference objects.
            prefix=b"\x1d\x12" if leaf_id==0x3b3 else b"\x12"
            need(sig[at:at+len(prefix)]==prefix,label)
            arg,end=coded_index(sig,at+len(prefix))
        except StageStorageError:
            raise
        except ValueError:
            raise StageStorageError(label) from None
        need(end==len(sig) and arg&3==1 and 0<arg>>2<=len(self.refs),label)
        ref,_,_=self.row(arg)
        arg_table,target=self.scoped(ref,module,arg_name)
        self.prove_engine_object(arg_table,target,module)
        base=self.types[0x3a3]
        engine=base.Extends
        params=rows(self.tables,"GenericParam")
        need(type_name(base)=="AssetLoader`1" and base.Flags.tdAutoLayout and
             not base.Flags.tdExplicitLayout and not base.Flags.tdSequentialLayout and
             not base.Flags.tdInterface and id(base) not in self.explicit and
             [g.Number for g in params if g.Owner.row is base]==[0] and
             table_name(engine)=="TypeRef" and id(engine.row) in self.ref_ids,label)
        self.scoped(engine.row,"UnityEngine.CoreModule","UnityEngine.MonoBehaviour")
        nested=rows(self.tables,"NestedClass")
        for rid,name,arity in ((0x3a5,"AssetContainer`1",2),(0x3a6,"LoadOperation",1)):
            child=self.types[rid-1]
            parent=child.Extends
            need(type_name(child)==name and not child.Flags.tdInterface and
                 [r.EnclosingClass.row for r in nested if r.NestedClass.row is child]==[base] and
                 sorted(g.Number for g in params if g.Owner.row is child)==list(range(arity)) and
                 table_name(parent)=="TypeRef" and id(parent.row) in self.ref_ids,label)
            self.scoped(parent.row,"mscorlib","System.Object")
        for rid,name in ((0x3b0,"RuntimeSceneAssetDatabase"),(0x3a9,"AssetLocationDatabase")):
            child=self.types[rid-1]
            parent=child.Extends
            need(type_name(child)==name and not child.Flags.tdInterface and id(child) not in self.generic and
                 table_name(parent)=="TypeRef" and id(parent.row) in self.ref_ids,label)
            self.scoped(parent.row,"UnityEngine.CoreModule","UnityEngine.ScriptableObject")
        self.resolve_closed_container(0x25,2)
        fields=list(self.row_fields(base))
        need(tuple(f[0] for f in fields)==tuple(token(0x04001510+i) for i in range(5)) and
             tuple(f[2].hex() for f in fields)==ASSET_LOADER_FIELDS,label)
        return {"typedef_token":0x020003a4,"assembly_sha256":self.digest,
                "instance_payload_bytes":20,
                "fields":{token(0x04001510+i):{"offset":i*4,"width":1 if i==4 else 4,
                                               "reference":i!=4} for i in range(5)}}

    def sprite_atlas_request_storage(self,decl,field_token,sig):
        """Only a closed request Dictionary reference, not callback dispatch."""
        label="unverified_sprite_atlas_request_storage"
        need(self.digest==ASSET_LOADER_GAME_SHA and self.type_ids.get(id(decl))==0x3b2
             and type_name(decl)=="SpriteAtlasLoader" and field_token=="0x0400156a" and
             sig==bytes.fromhex("06151225020e1512050115125d01128085"),label)
        token_,name=self.resolve_closed_container(0x25,2)
        self.resolve_closed_container(5,1)
        action,_,_=self.row(0x5d)
        if type_name(action)=="System.Action`1":
            # The user-managed queue uses the signed Mono delegate, not
            # necessarily the UnityAction used by an engine event.
            self.resolve_closed_container(0x5d,1)
        else:
            table,target=self.scoped(action,"UnityEngine.CoreModule","UnityEngine.Events.UnityAction`1")
            types=rows(table,"TypeDef")
            parent=target.Extends
            need(len(types)>=0x1f6 and types[0x1f5] is target and target.Flags.tdSealed and
                 not target.Flags.tdInterface and not target.Flags.tdAbstract and not target.FieldList and
                 [g.Number for g in rows(table,"GenericParam") if g.Owner.row is target]==[0] and
                 table_name(parent)=="TypeRef" and any(row is parent.row for row in rows(table,"TypeRef")),label)
            self.scoped(parent.row,"mscorlib","System.MulticastDelegate")
            invoke=[e.row for e in target.MethodList if str(e.row.Name)=="Invoke"]
            need(len(invoke)==1 and not invoke[0].Flags.mdStatic and invoke[0].ImplFlags.miRuntime and
                 int(invoke[0].Rva)==0 and blob(invoke[0].Signature)==b"\x20\x01\x01\x13\x00",label)
        atlas,_,_=self.row(0x85)
        table,target=self.scoped(atlas,"UnityEngine.CoreModule","UnityEngine.U2D.SpriteAtlas")
        self.prove_engine_object(table,target,"UnityEngine.CoreModule")
        return token_,name

    def empty_ui_prefix(self,ref):
        need(type_name(ref)==UI_BEHAVIOUR,"unverified_component_inheritance")
        table,base=self.scoped(ref,UNITY_UI,UI_BEHAVIOUR)
        parent=base.Extends
        fields=rows(table,"Field")
        need(base.Flags.tdAutoLayout and not base.Flags.tdInterface and not base.Flags.tdExplicitLayout
             and not base.Flags.tdSequentialLayout and not any(e.Owner.row is base for e in rows(table,"GenericParam"))
             and not any(e.Parent.row is base for e in rows(table,"ClassLayout"))
             and all(any(row is edge.row for row in fields) and edge.row.Flags.fdStatic
                     for edge in base.FieldList)
             and table_name(parent)=="TypeRef" and parent.row is not None
             and any(row is parent.row for row in rows(table,"TypeRef"))
             and type_name(parent.row)=="UnityEngine.MonoBehaviour",
             "unverified_ui_zero_prefix")
        self.scoped(parent.row,"UnityEngine.CoreModule","UnityEngine.MonoBehaviour")

    def empty_rewired_store(self,ref):
        """No inherited managed fields for the exact audited Rewired store."""
        label="unverified_rewired_store_prefix"
        table,base=self.scoped(ref,REWIRED,REWIRED_EMPTY_STORE)
        image=self.linked_image(ref.ResolutionScope.row,REWIRED)
        digest=hashlib.sha256(bytes(image.__data__)).hexdigest()
        definitions=rows(table,"TypeDef")
        parent=base.Extends
        need(image.net.mdtables is table and digest==AUDITED_REWIRED_SHA and
             len(definitions)>=REWIRED_EMPTY_STORE_RID and definitions[REWIRED_EMPTY_STORE_RID-1] is base
             and base.Flags.tdAutoLayout and not base.Flags.tdSequentialLayout and
             not base.Flags.tdExplicitLayout and not base.Flags.tdInterface and not base.FieldList and
             not any(edge.Owner.row is base for edge in rows(table,"GenericParam")) and
             not any(edge.Parent.row is base for edge in rows(table,"ClassLayout")) and
             table_name(parent)=="TypeRef" and parent.row is not None and
             any(row is parent.row for row in rows(table,"TypeRef")) and
             type_name(parent.row)=="UnityEngine.MonoBehaviour",label)
        self.scoped(parent.row,"UnityEngine.CoreModule","UnityEngine.MonoBehaviour")
        return {"assembly":REWIRED+".dll","assembly_sha256":digest,
                "typedef_token":0x02000000|REWIRED_EMPTY_STORE_RID,"instance_payload_bytes":0}

    def rewired_input_prefix(self,ref):
        """Record the scoped ARM32 storage prefix, not Rewired behavior."""
        label="unverified_rewired_input_prefix"
        table,base=self.scoped(ref,REWIRED,REWIRED_INPUT_BASE)
        image=self.linked_image(ref.ResolutionScope.row,REWIRED)
        digest=hashlib.sha256(bytes(image.__data__)).hexdigest()
        defs=rows(table,"TypeDef")
        refs=rows(table,"TypeRef")
        fields=rows(table,"Field")
        explicit={id(edge.Field.row) for edge in rows(table,"FieldLayout")}
        generic={id(edge.Owner.row) for edge in rows(table,"GenericParam")}
        parent=base.Extends
        need(image.net.mdtables is table and digest==AUDITED_REWIRED_SHA and
             len(defs)>0x278 and defs[REWIRED_INPUT_BASE_RID-1] is base and
             base.Flags.tdAutoLayout and not base.Flags.tdSequentialLayout and
             not base.Flags.tdExplicitLayout and not base.Flags.tdInterface and id(base) not in generic and
             not any(edge.Parent.row is base for edge in rows(table,"ClassLayout")) and
             table_name(parent)=="TypeRef" and any(row is parent.row for row in refs),label)
        self.scoped(parent.row,"UnityEngine.CoreModule","UnityEngine.MonoBehaviour")
        actual=[edge.row for edge in base.FieldList]
        need(len(actual)==len(REWIRED_INPUT_FIELDS) and len(fields)>=0xcb4,label)
        for i,(field,signature) in enumerate(zip(actual,REWIRED_INPUT_FIELDS)):
            need(field is fields[0xca9+i] and not field.Flags.fdStatic and not field.Flags.fdLiteral and
                 not field.Flags.fdHasFieldRVA and id(field) not in explicit and
                 blob(field.Signature).hex()==signature,label)
        for rid,name,module,expected in (
                (0x198,"Rewired.Data.UserData","mscorlib","System.Object"),
                (0xcf,"Rewired.Data.ControllerDataFiles","UnityEngine.CoreModule","UnityEngine.ScriptableObject"),
                (0x277,"Rewired.Platforms.EditorPlatform","mscorlib","System.Enum"),
                (0x276,"Rewired.Platforms.Platform","mscorlib","System.Enum"),
                (0x278,"Rewired.Platforms.WebplayerPlatform","mscorlib","System.Enum")):
            target=defs[rid-1]
            parent=target.Extends
            need(type_name(target)==name and not target.Flags.tdInterface and id(target) not in generic and
                 table_name(parent)=="TypeRef" and any(row is parent.row for row in refs),label)
            self.scoped(parent.row,module,expected)
            if expected=="System.Enum":
                instance=[e.row for e in target.FieldList if not e.row.Flags.fdStatic]
                need(len(instance)==1 and any(f is instance[0] for f in fields) and
                     str(instance[0].Name)=="value__" and instance[0].Flags.fdRTSpecialName and
                     not instance[0].Flags.fdLiteral and not instance[0].Flags.fdHasFieldRVA and
                     id(instance[0]) not in explicit and blob(instance[0].Signature)==b"\x06\x08",label)
        offset=0
        scoped_fields={}
        for i,width in enumerate(REWIRED_INPUT_FIELD_SIZES):
            offset=(offset+width-1)&-width
            scoped_fields[token(0x04000caa+i)]={"offset":offset,"width":width,"reference":i in (1,2)}
            offset+=width
        return {"assembly":REWIRED+".dll","assembly_sha256":digest,
                "typedef_token":0x02000000|REWIRED_INPUT_BASE_RID,
                "instance_payload_bytes":offset,"fields":scoped_fields}

    def nested_engine_reference(self,row):
        """Walk original TypeRefs and linked NestedClass ownership together."""
        parts=[]
        visited=set()
        current=row
        while table_name(current.ResolutionScope)=="TypeRef":
            parent=current.ResolutionScope.row
            need(id(current) not in visited and len(parts)<8 and id(parent) in self.ref_ids
                 and not str(current.TypeNamespace or "") and str(current.TypeName or ""),
                 "nested_reference_source_chain_unverified")
            visited.add(id(current))
            parts.append(str(current.TypeName))
            current=parent
        scope=current.ResolutionScope
        declared=str(scope.row.Name) if table_name(scope)=="AssemblyRef" and scope.row is not None else ""
        need(declared,"nested_reference_terminal_scope_kind_unverified")
        if declared=="mscorlib":
            raise StageStorageError("nested_reference_clr_storage_unverified")
        root=type_name(current)
        need(declared in ENGINE_OBJECT_IMAGE_SCOPES and root.startswith("UnityEngine."),
             "nested_reference_external_image_unverified")
        table,target=self.scoped(current,declared,root)
        defs={id(row) for row in rows(table,"TypeDef")}
        constraints={id(row.Owner.row) for row in rows(table,"GenericParam")}
        edges=rows(table,"NestedClass")
        need(parts and id(target) not in constraints,"nested_reference_open_generic_unverified")
        for part in reversed(parts):
            choices=[edge.NestedClass.row for edge in edges if edge.EnclosingClass.row is target
                     and id(edge.NestedClass.row) in defs and str(edge.NestedClass.row.TypeName)==part
                     and not str(edge.NestedClass.row.TypeNamespace or "")]
            need(len(choices)==1,"nested_reference_linked_owner_unverified")
            target=choices[0]
            need(id(target) not in constraints,"nested_reference_open_generic_unverified")
        self.prove_engine_object(table,target,declared)
        return root+"+"+"+".join(reversed(parts))

    def closed_local_base(self,row,base_rid,arity):
        """Read an exact same-image TypeSpec; no generic instance layout is inferred."""
        reason="unverified_veggies_closed_reference"
        parent=row.Extends
        specs=rows(self.tables,"TypeSpec")
        index=getattr(parent,"row_index",None)
        need(table_name(parent)=="TypeSpec" and type(index) is int and 0<index<=len(specs)
             and parent.row is specs[index-1],reason)
        sig=blob(parent.row.Signature)
        need(4<=len(sig)<=24 and sig[:2]==b"\x15\x12",reason)
        try:
            base,pos=coded_index(sig,2)
            count,pos=coded_index(sig,pos)
            need(base==base_rid<<2 and count==arity,reason)
            out=[]
            for _ in range(count):
                need(pos<len(sig) and sig[pos] in (0x11,0x12),reason)
                kind=sig[pos]
                arg,pos=coded_index(sig,pos+1)
                need(arg&3==0 and 0<arg>>2<=len(self.types),reason)
                out.append((kind,arg>>2))
        except StageStorageError:
            raise
        except ValueError:
            raise StageStorageError(reason) from None
        need(pos==len(sig),reason)
        return tuple(out)

    def prove_veggies_properties_reference(self,row):
        """Prove one reference field, not the object's generic methods or payload."""
        reason="unverified_veggies_closed_reference"
        identities={4:"LevelProperties",0x2e3:"Veggies",0x2e5:"States",0x2e6:"Pattern",
                    0x2e7:"State",0x479:"AbstractLevelProperties`3",0x47b:"AbstractLevelState`2"}
        need(len(self.types)>=max(identities),reason)
        defs={i:self.types[i-1] for i in identities}
        need(all(type_name(r)==identities[i] and not r.Flags.tdInterface for i,r in defs.items())
             and defs[0x2e3] is row,reason)
        owners=rows(self.tables,"NestedClass")
        for i,outers in ((0x2e3,{4}),(0x2e5,{4,0x2e3}),(0x2e6,{4,0x2e3}),(0x2e7,{4,0x2e3})):
            matches=[e.EnclosingClass.row for e in owners if e.NestedClass.row is defs[i]]
            need(len(matches)==1 and any(matches[0] is defs[outer] for outer in outers),reason)
        for i,n in ((0x479,3),(0x47b,2)):
            base=defs[i]
            need(sorted(g.Number for g in rows(self.tables,"GenericParam")
                        if g.Owner.row is base)==list(range(n)),reason)
            parent=base.Extends
            need(table_name(parent)=="TypeRef" and id(parent.row) in self.ref_ids
                 and type_name(parent.row)=="System.Object",reason)
            self.scoped(parent.row,"mscorlib","System.Object")
        for i in (0x2e5,0x2e6):
            need(self.value_shape(i<<2)==(4,4),reason)
        state=defs[0x2e7]
        need(id(state) not in self.generic,reason)
        enums=((0x11,0x2e5),(0x11,0x2e6))
        need(set(self.closed_local_base(state,0x47b,2))==set(enums),reason)
        args=self.closed_local_base(row,0x479,3)
        need(args[0]==(0x12,0x2e7) and set(args[1:])==set(enums),reason)

    def prove_ui_nested_event_reference(self,row):
        """Prove known nested UnityEvent<T> subclass references, not events."""
        enclosing=[r.EnclosingClass.row for r in rows(self.tables,"NestedClass") if r.NestedClass.row is row]
        shape=(type_name(enclosing[0]),str(row.TypeName)) if len(enclosing)==1 and enclosing[0] is not None else ()
        expected=UI_EVENT_ARGS.get(shape)
        if expected is None:
            return False
        label="unverified_ui_closed_event_"
        parent=row.Extends
        need(id(enclosing[0]) in self.type_ids and not row.Flags.tdInterface
             and not row.Flags.tdAbstract and id(row) not in self.generic,label+"receiver")
        need(parent.row is not None and any(r is parent.row for r in rows(self.tables,"TypeSpec")),label+"spec")
        sig=blob(parent.row.Signature)
        need(sig[:2]==b"\x15\x12",label+"signature")
        try:
            base,at=coded_index(sig,2)
            arity,at=coded_index(sig,at)
        except ValueError:
            raise StageStorageError(label+"format") from None
        need(base&3==1 and arity==1 and sig[at:]==bytes([expected]),label+"argument")
        ref,_,_=self.row(base)
        table,generic=self.scoped(ref,"UnityEngine.CoreModule","UnityEngine.Events.UnityEvent`1")
        params=[g for g in rows(table,"GenericParam") if g.Owner.row is generic]
        parent=generic.Extends
        # The subclass is concrete. Abstract-vs-concrete of the authenticated
        # generic base does not change reference representation.
        need(not generic.Flags.tdInterface and len(params)==1 and params[0].Number==0 and
             not any(g.Owner.row is params[0] for g in rows(table,"GenericParamConstraint")),label+"generic")
        need(table_name(parent)=="TypeDef" and parent.row is not None and
             any(r is parent.row for r in rows(table,"TypeDef")) and
             type_name(parent.row)=="UnityEngine.Events.UnityEventBase",label+"parent")
        self.prove_engine_event_reference(table,parent.row,"UnityEngine.CoreModule")
        return True

    def is_reference(self,row):
        need(id(row) not in self.generic,"unsupported_generic_storage")
        if table_name(getattr(row,"Extends",None))=="TypeSpec":
            if self.assembly==ASSEMBLY and self.type_ids.get(id(row))==0x2e3:
                self.prove_veggies_properties_reference(row)
                return
            if self.assembly==UNITY_UI+".dll" and self.prove_ui_nested_event_reference(row):
                return
        need(parent_type_name(row) not in ("System.ValueType","System.Enum"),
             "misdeclared_reference_storage")

    def prove_engine_object(self,table,target,module):
        """Close actual CLR inheritance within linked official Unity assemblies."""
        trail=set()
        while True:
            key=id(table),id(target),module
            if key in self.engine_object_cache:
                break
            need(key not in trail and len(trail)<16,"engine_reference_inheritance_unverified")
            trail.add(key)
            need(not target.Flags.tdInterface and
                 not any(g.Owner.row is target for g in rows(table,"GenericParam")),
                 "engine_reference_inheritance_unverified")
            name=type_name(target)
            parent=target.Extends
            if name=="UnityEngine.Object":
                need(module=="UnityEngine.CoreModule" and table_name(parent)=="TypeRef"
                     and parent.row is not None,"engine_reference_unverified_root")
                self.scoped(parent.row,"mscorlib","System.Object")
                break
            if table_name(parent)=="TypeDef":
                need(parent.row is not None and any(row is parent.row for row in rows(table,"TypeDef")),
                     "engine_reference_inheritance_unverified")
                target=parent.row
                continue
            need(table_name(parent)=="TypeRef" and parent.row is not None
                 and any(row is parent.row for row in rows(table,"TypeRef")),
                 "engine_reference_inheritance_unverified")
            ref=parent.row
            scope=ref.ResolutionScope
            want=type_name(ref)
            declared=str(scope.row.Name) if table_name(scope)=="AssemblyRef" and scope.row is not None else ""
            if declared=="UnityEngine":
                declared=str(self.engine_forwarder(ref,want).Name)
            need(declared in ENGINE_OBJECT_IMAGE_SCOPES and want.startswith("UnityEngine."),
                 "engine_reference_inheritance_unverified")
            table,target=self.scoped(ref,declared,want)
            module=declared
        self.engine_object_cache.update(trail)

    def prove_system_core_action(self,table,target):
        """Only the original signed, non-generic System.Core Action delegate."""
        definitions=rows(table,"TypeDef")
        parent=target.Extends
        need(len(definitions)>=0x5b and definitions[0x5a] is target
             and type_name(target)=="System.Action" and target.Flags.tdSealed
             and not target.Flags.tdInterface and not target.Flags.tdAbstract
             and len(target.FieldList)==0
             and table_name(parent)=="TypeRef" and parent.row is not None
             and any(row is parent.row for row in rows(table,"TypeRef")),
             "system_core_action_unverified_definition")
        self.scoped(parent.row,"mscorlib","System.MulticastDelegate")
        invoke=[edge.row for edge in target.MethodList if str(edge.row.Name)=="Invoke"]
        need(len(invoke)==1 and not invoke[0].Flags.mdStatic and invoke[0].ImplFlags.miRuntime
             and int(invoke[0].Rva)==0 and blob(invoke[0].Signature)==b"\x20\x00\x01",
             "system_core_action_unverified_invoke")

    def prove_engine_event_reference(self,table,target,module):
        """Verify pointer storage for known UnityEvent class/delegate roots."""
        name=type_name(target)
        need(module=="UnityEngine.CoreModule" and
             name in ("UnityEngine.Events.UnityAction","UnityEngine.Events.UnityEvent",
                      "UnityEngine.Events.UnityEventBase") and
             not target.Flags.tdInterface,"unverified_engine_event_reference")
        parent=target.Extends
        if name=="UnityEngine.Events.UnityAction":
            need(target.Flags.tdSealed and not target.Flags.tdAbstract and not target.FieldList and
                 table_name(parent)=="TypeRef" and parent.row is not None and
                 any(r is parent.row for r in rows(table,"TypeRef")),"unverified_engine_event_reference")
            self.scoped(parent.row,"mscorlib","System.MulticastDelegate")
            invoke=[e.row for e in target.MethodList if str(e.row.Name)=="Invoke"]
            need(len(invoke)==1 and not invoke[0].Flags.mdStatic and invoke[0].ImplFlags.miRuntime and
                 int(invoke[0].Rva)==0 and blob(invoke[0].Signature)==b"\x20\x00\x01",
                 "unverified_engine_event_reference")
            return
        if name=="UnityEngine.Events.UnityEvent":
            need(not target.Flags.tdAbstract and table_name(parent)=="TypeDef" and
                 parent.row is not None and any(r is parent.row for r in rows(table,"TypeDef")) and
                 type_name(parent.row)=="UnityEngine.Events.UnityEventBase",
                 "unverified_engine_event_reference")
            target=parent.row
            parent=target.Extends
        need(target.Flags.tdAbstract and not target.Flags.tdInterface and
             not any(g.Owner.row is target for g in rows(table,"GenericParam")) and
             table_name(parent)=="TypeRef" and parent.row is not None and
             any(r is parent.row for r in rows(table,"TypeRef")),"unverified_engine_event_reference")
        self.scoped(parent.row,"mscorlib","System.Object")

    def prove_plain_engine_reference(self,table,target):
        """Prove one ARM32 reference, not these native-backed object internals."""
        parent=target.Extends
        need(not target.Flags.tdInterface and not target.Flags.tdAbstract and
             table_name(parent)=="TypeRef" and parent.row is not None and
             any(r is parent.row for r in rows(table,"TypeRef")),
             "unverified_plain_engine_reference")
        self.scoped(parent.row,"mscorlib","System.Object")

    def linked_tween_storage(self,coded,arity,sig,at):
        """Accept only real closed TweenRunner<ColorTween|FloatTween> references.

        The generic argument is not inlined into this CLR class-reference
        slot. Verify the actual struct constraint and InterfaceImpl edge;
        do not pretend to know the runner or argument's internal payload.
        """
        if self.assembly!=UNITY_UI+".dll" or coded&3 or arity!=1:
            return None
        generic,_,token=self.row(coded)
        if type_name(generic)!=TWEEN_RUNNER:
            return None
        label="unverified_ui_tween_storage"
        need(at<len(sig) and sig[at]==0x11,label)
        try:
            arg,end=coded_index(sig,at+1)
        except ValueError:
            raise StageStorageError(label) from None
        value,kind,_=self.row(arg)
        need(not kind and type_name(value) in TWEEN_VALUES and id(value) not in self.generic and
             not generic.Flags.tdInterface and not generic.Flags.tdAbstract,label)
        parent=generic.Extends
        need(table_name(parent)=="TypeRef" and id(parent.row) in self.ref_ids,label)
        self.scoped(parent.row,"mscorlib","System.Object")
        value_parent=value.Extends
        need(table_name(value_parent)=="TypeRef" and id(value_parent.row) in self.ref_ids,label)
        self.scoped(value_parent.row,"mscorlib","System.ValueType")
        g=[r for r in rows(self.tables,"GenericParam") if r.Owner.row is generic]
        need(len(g)==1 and g[0].Number==0 and g[0].Flags.gpNotNullableValueTypeConstraint
             and g[0].Flags.gpDefaultConstructorConstraint and not g[0].Flags.gpReferenceTypeConstraint,label)
        constraints=[r.Constraint for r in rows(self.tables,"GenericParamConstraint") if r.Owner.row is g[0]]
        interfaces=[r.row for r in constraints if table_name(r)=="TypeDef" and r.row is not None and
                    id(r.row) in self.type_ids and type_name(r.row)==TWEEN_INTERFACE]
        need(len(interfaces)==1 and interfaces[0].Flags.tdInterface and id(interfaces[0]) not in self.generic,label)
        for constraint in constraints:
            if constraint.row is interfaces[0]:
                continue
            need(table_name(constraint)=="TypeRef" and constraint.row is value_parent.row,label)
        implementations=[r.Interface for r in rows(self.tables,"InterfaceImpl") if r.Class.row is value]
        need(sum(table_name(r)=="TypeDef" and r.row is interfaces[0] for r in implementations)==1,label)
        return token,type_name(generic),end

    def prove_rewired_reference_storage(self,ref,name,arity=0):
        """Prove only pointer storage for the exact linked Rewired image."""
        label="unverified_rewired_reference_storage"
        need(self.assembly==ASSEMBLY and self.digest==ASSET_LOADER_GAME_SHA and
             name.startswith("Rewired.") and table_name(ref.ResolutionScope)=="AssemblyRef" and
             ref.ResolutionScope.row is not None and str(ref.ResolutionScope.row.Name)==REWIRED,label)
        table,target=self.scoped(ref,REWIRED,name)
        image=self.linked_image(ref.ResolutionScope.row,REWIRED)
        need(image.net.mdtables is table and
             hashlib.sha256(bytes(image.__data__)).hexdigest()==AUDITED_REWIRED_SHA,label)
        types={id(r) for r in rows(table,"TypeDef")}
        refs={id(r) for r in rows(table,"TypeRef")}
        params=rows(table,"GenericParam")
        need(sorted(p.Number for p in params if p.Owner.row is target)==list(range(arity)),label)
        trail=set()
        while True:
            need(id(target) in types and id(target) not in trail and len(trail)<16 and
                 not target.Flags.tdInterface,label)
            trail.add(id(target))
            edge=target.Extends
            if table_name(edge)=="TypeDef":
                target=edge.row
                need(target is not None and not any(g.Owner.row is target for g in params),label)
                continue
            need(table_name(edge)=="TypeRef" and edge.row is not None and id(edge.row) in refs,label)
            parent=type_name(edge.row)
            if parent in ("System.Object","System.MulticastDelegate"):
                self.scoped(edge.row,"mscorlib",parent)
                return
            if parent in ("UnityEngine.MonoBehaviour","UnityEngine.ScriptableObject"):
                core,t=self.scoped(edge.row,"UnityEngine.CoreModule",parent)
                self.prove_engine_object(core,t,"UnityEngine.CoreModule")
                return
            raise StageStorageError(label)

    def resolve_reference(self,coded):
        row,kind,tok=self.row(coded)
        name=type_name(row)
        if not kind:
            try:
                self.is_reference(row)
            except StageStorageError as exc:
                exc.private.update(type_name=name,type_token=tok)
                raise
            return tok,name
        scope=row.ResolutionScope
        declared=str(scope.row.Name) if table_name(scope)=="AssemblyRef" and scope.row is not None else ""
        detail={"type_token":tok,"type_name":name,"scope_kind":table_name(scope),"assembly":declared}
        try:
            if table_name(scope)=="TypeRef":
                return tok,self.nested_engine_reference(row)
            if self.assembly==ASSEMBLY and name==REWIRED_EMPTY_STORE:
                self.empty_rewired_store(row)
                return tok,name
            if self.assembly==ASSEMBLY and declared==REWIRED:
                self.prove_rewired_reference_storage(row,name)
                return tok,name
            module=ENGINE_REF_SCOPES.get(name) or PLAIN_ENGINE_REF_SCOPES.get(name)
            if name in CLR_REFERENCE_TYPES:
                module="mscorlib"
            # The original linked Unity/Mono profile defines non-generic
            # System.Action in signed System.Core, not always mscorlib.
            core_action=name=="System.Action" and declared=="System.Core"
            if core_action:
                module=declared
            fallback=module is None
            if fallback:
                if not declared:
                    kind=table_name(scope)
                    raise StageStorageError({"Module":"unsupported_module_local_typeref",
                                             "ModuleRef":"unsupported_module_ref_typeref",
                                             "AssemblyRef":"unresolved_assembly_ref_typeref"}.get(
                                                 kind,"unsupported_direct_reference_scope_kind"))
                if declared=="mscorlib":
                    raise StageStorageError("unsupported_reference_clr_class")
                # Both the source AssemblyRef and the linked raw class must
                # match. Do not infer a type from its namespace or filename.
                if declared=="UnityEngine" and name.startswith("UnityEngine."):
                    declared=str(self.engine_forwarder(row,name).Name)
                need(declared in ENGINE_OBJECT_IMAGE_SCOPES and name.startswith("UnityEngine."),
                     "unsupported_reference_external_image")
                module=declared
            table,target=self.scoped(row,module,name)
            need(not any(g.Owner.row is target for g in rows(table,"GenericParam")),
                 "unsupported_generic_storage")
            need(parent_type_name(target) not in ("System.ValueType","System.Enum"),
                 "misdeclared_reference_storage")
            if core_action:
                self.prove_system_core_action(table,target)
            elif name in ("UnityEngine.Events.UnityAction","UnityEngine.Events.UnityEvent",
                          "UnityEngine.Events.UnityEventBase"):
                self.prove_engine_event_reference(table,target,module)
            elif name in PLAIN_ENGINE_REF_SCOPES:
                self.prove_plain_engine_reference(table,target)
            elif fallback:
                self.prove_engine_object(table,target,module)
        except StageStorageError as exc:
            exc.private.update(detail)
            raise
        return tok,name

    def prove_local_generic_reference(self,row,arity):
        """A verified same-image closed class is a managed reference slot.

        This authenticates only the slot, not allocation of the generic
        instance, argument constraints, method execution or a fake payload.
        """
        label="unsupported_generic_storage"
        need(self.assembly==ASSEMBLY and self.digest==ASSET_LOADER_GAME_SHA and
             id(row) in self.type_ids and not row.Flags.tdInterface,label)
        params=[g for g in rows(self.tables,"GenericParam") if g.Owner.row is row]
        need(sorted(g.Number for g in params)==list(range(arity)),label)
        trail=set()
        while True:
            need(id(row) not in trail and len(trail)<16 and not row.Flags.tdInterface,label)
            trail.add(id(row))
            parent=row.Extends
            if table_name(parent)=="TypeDef":
                need(parent.row is not None and id(parent.row) in self.type_ids,label)
                row=parent.row
                continue
            need(table_name(parent)=="TypeRef" and parent.row is not None and
                 id(parent.row) in self.ref_ids,label)
            name=type_name(parent.row)
            need(name in ("System.Object","System.MulticastDelegate"),label)
            self.scoped(parent.row,"mscorlib",name)
            return

    def resolve_closed_container(self,coded,arity):
        label="unsupported_generic_storage"
        kind=coded&3
        need(kind in (0,1) and 0<coded>>2<=len(self.refs if kind else self.types),label)
        row,_,tok=self.row(coded)
        name=type_name(row)
        if kind==0:
            self.prove_local_generic_reference(row,arity)
            return tok,name
        delegate=MONO_CLOSED_DELEGATES.get(name)
        scope=getattr(row,"ResolutionScope",None)
        declared=str(scope.row.Name) if table_name(scope)=="AssemblyRef" and scope.row is not None else ""
        if declared==REWIRED and self.assembly==ASSEMBLY:
            self.prove_rewired_reference_storage(row,name,arity)
            return tok,name
        if not delegate and declared in ("mscorlib","System.Core"):
            match=re.fullmatch(r"System\.(Action|Func)`([1-4])",name)
            if match and int(match[2])==arity:
                action=match[1]=="Action"
                inputs=arity if action else arity-1
                result=b"\x01" if action else bytes((0x13,arity-1))
                signature=bytes((0x20,inputs))+result+b"".join(bytes((0x13,i)) for i in range(inputs))
                delegate=(declared,None,arity,signature)
        is_hashset=name==MONO_HASHSET
        if delegate:
            module,rid,count,invoke_sig=delegate
        elif is_hashset:
            module,rid,count="System.Core",0x11,1
        else:
            module,rid,count="mscorlib",None,CLR_CONTAINER_ARITIES.get(name)
        need(count==arity,label)
        table,target=self.scoped(row,module,name)
        definitions=rows(table,"TypeDef")
        params=sorted(g.Number for g in rows(table,"GenericParam") if g.Owner.row is target)
        parent=target.Extends
        need(any(r is target for r in definitions) and params==list(range(arity)) and
             not target.Flags.tdInterface and not target.Flags.tdAbstract and (rid is None or
             (rid<=len(definitions) and definitions[rid-1] is target)),label)
        if delegate:
            need(target.Flags.tdSealed and not target.FieldList,label)
            self.prove_closed_clr_parent(table,parent,module,"System.MulticastDelegate",label)
            invoke=[edge.row for edge in target.MethodList if str(edge.row.Name)=="Invoke"]
            need(len(invoke)==1 and not invoke[0].Flags.mdStatic and invoke[0].ImplFlags.miRuntime
                 and int(invoke[0].Rva)==0 and blob(invoke[0].Signature)==invoke_sig,label)
        else:
            self.prove_closed_clr_parent(table,parent,module,"System.Object",label)
        return tok,name

    def prove_closed_clr_parent(self,table,parent,module,name,label):
        if module=="mscorlib":
            matches=[x for x in rows(table,"TypeDef") if type_name(x)==name]
            need(len(matches)==1 and table_name(parent)=="TypeDef" and parent.row is matches[0],label)
        else:
            need(table_name(parent)=="TypeRef" and parent.row is not None and
                 any(row is parent.row for row in rows(table,"TypeRef")),label)
            self.scoped(parent.row,"mscorlib",name)

    def driven_rect_tracker(self,ref):
        """Verify the embedded List reference of the original CoreModule struct."""
        label="unverified_driven_rect_tracker"
        table,target=self.scoped(ref,"UnityEngine.CoreModule",UI_TRACKER)
        parent=target.Extends
        need(target.Flags.tdSequentialLayout and not target.Flags.tdExplicitLayout and
             not target.Flags.tdAutoLayout and not any(g.Owner.row is target for g in rows(table,"GenericParam")) and
             table_name(parent)=="TypeRef" and parent.row is not None and
             any(r is parent.row for r in rows(table,"TypeRef")),label)
        self.scoped(parent.row,"mscorlib","System.ValueType")
        fields=[e.row for e in target.FieldList if not e.row.Flags.fdStatic]
        declared=[r for r in rows(table,"ClassLayout") if r.Parent.row is target]
        if not fields:
            if len(declared)==1 and declared[0].ClassSize==1 and declared[0].PackingSize in (0,1):
                return 1,1
            need(not declared and not target.FieldList,"unverified_driven_rect_tracker_empty_size")
            core=self.md.load(self.md.directory/"UnityEngine.CoreModule.dll")
            need(core.net.mdtables is table and
                 hashlib.sha256(bytes(core.__data__)).hexdigest()==MEASURED_TRACKER_ZERO_SHA,
                 "unverified_driven_rect_tracker_empty_size")
            # No field, native pointer, or pack changes with pointer width.
            return 0,1
        need(not declared,label)
        need(len(fields)==1 and str(fields[0].Name)=="m_Tracked" and
             any(r is fields[0] for r in rows(table,"Field")) and
             not fields[0].Flags.fdHasFieldRVA and not fields[0].Flags.fdLiteral and
             not any(r.Field.row is fields[0] for r in rows(table,"FieldLayout")),label)
        sig=blob(fields[0].Signature)
        need(sig[:3]==b"\x06\x15\x12",label)
        try:
            base,at=coded_index(sig,3)
            n,at=coded_index(sig,at)
            need(n==1 and sig[at:at+1]==b"\x12",label)
            arg,end=coded_index(sig,at+1)
        except ValueError:
            raise StageStorageError(label) from None
        refs,types=rows(table,"TypeRef"),rows(table,"TypeDef")
        need(end==len(sig) and base&3==1 and 0<base>>2<=len(refs) and arg&3 in (0,1),label)
        lt,generic=self.scoped(refs[(base>>2)-1],"mscorlib","System.Collections.Generic.List`1")
        parent=generic.Extends
        g=[r for r in rows(lt,"GenericParam") if r.Owner.row is generic]
        need(len(g)==1 and g[0].Number==0 and not generic.Flags.tdInterface and not generic.Flags.tdAbstract and
             table_name(parent)=="TypeDef" and parent.row is not None and
             any(r is parent.row for r in rows(lt,"TypeDef")) and type_name(parent.row)=="System.Object",label)
        args=refs if arg&3 else types
        need(0<arg>>2<=len(args),label)
        rect=args[(arg>>2)-1]
        if arg&3:
            self.scoped(rect,"UnityEngine.CoreModule","UnityEngine.RectTransform")
        else:
            need(type_name(rect)=="UnityEngine.RectTransform" and not rect.Flags.tdInterface
                 and not any(r.Owner.row is rect for r in rows(table,"GenericParam")),label)
        return 4,4

    def engine_i32_enum(self,ref,name):
        label="unverified_engine_i32_enum"
        scope=ref.ResolutionScope
        need(table_name(scope)=="AssemblyRef" and scope.row is not None,label)
        module=str(scope.row.Name)
        if module=="UnityEngine":
            module=str(self.engine_forwarder(ref,name).Name)
        need(module in ENGINE_I32_ENUMS[name],label)
        table,target=self.scoped(ref,module,name)
        parent=target.Extends
        need(not target.Flags.tdInterface and not target.Flags.tdAbstract and
             not any(g.Owner.row is target for g in rows(table,"GenericParam")) and
             not any(g.Parent.row is target for g in rows(table,"ClassLayout")) and
             table_name(parent)=="TypeRef" and parent.row is not None and
             any(r is parent.row for r in rows(table,"TypeRef")),label)
        self.scoped(parent.row,"mscorlib","System.Enum")
        fields=[e.row for e in target.FieldList if not e.row.Flags.fdStatic]
        need(len(fields)==1 and any(r is fields[0] for r in rows(table,"Field"))
             and str(fields[0].Name)=="value__" and blob(fields[0].Signature)==b"\x06\x08"
             and fields[0].Flags.fdRTSpecialName and fields[0].Flags.fdSpecialName
             and not fields[0].Flags.fdHasFieldRVA and not fields[0].Flags.fdLiteral
             and not any(r.Field.row is fields[0] for r in rows(table,"FieldLayout")),label)
        return 4,4

    def linked_ui_vertex_array(self,sig,at):
        """Authenticate UIVertex[] reference identity without claiming stride."""
        if self.assembly!=UNITY_UI+".dll" or sig[at:at+1]!=b"\x11":
            return None
        try:
            coded,end=coded_index(sig,at+1)
        except ValueError:
            return None
        if coded&3!=1 or not 0<coded>>2<=len(self.refs):
            return None
        ref,_,tok=self.row(coded)
        if type_name(ref)!=UI_VERTEX:
            return None
        table,vertex=self.scoped(ref,"UnityEngine.TextRenderingModule",UI_VERTEX)
        parent=vertex.Extends
        need(vertex.Flags.tdSequentialLayout and not vertex.Flags.tdExplicitLayout and
             not vertex.Flags.tdAutoLayout and not any(g.Owner.row is vertex for g in rows(table,"GenericParam"))
             and table_name(parent)=="TypeRef" and parent.row is not None
             and any(r is parent.row for r in rows(table,"TypeRef")),"unverified_ui_vertex_array")
        self.scoped(parent.row,"mscorlib","System.ValueType")
        return tok,end

    def game_language_value(self,row,trail):
        """Only the exact original localization struct, including typed padding."""
        label="unverified_language_value_layout"
        rid=self.type_ids[id(row)]
        name,sigs=LOCAL_LANGUAGE_VALUES[rid]
        need(self.digest==ASSET_LOADER_GAME_SHA and type_name(row)==name and
             id(row) not in trail and len(trail)<8 and id(row) not in self.explicit and
             id(row) not in self.generic and row.Flags.tdSequentialLayout and
             not row.Flags.tdAutoLayout and not row.Flags.tdExplicitLayout and not row.Flags.tdInterface,label)
        parent=row.Extends
        need(table_name(parent)=="TypeRef" and id(parent.row) in self.ref_ids,label)
        self.scoped(parent.row,"mscorlib","System.ValueType")
        members=list(self.row_fields(row))
        need(tuple(signature.hex() for _,_,signature in members)==sigs,label)
        refs=[]
        def resolve(kind,coded):
            if kind==0x11:
                width,alignment=self.value_shape(coded,(*trail,id(row)))
                return width,alignment,None,None
            tok,resolved=self.resolve_reference(coded)
            need(name=="LanguageLayoutGroup" and resolved=="UnityEngine.RectOffset",label)
            return 4,4,tok,"class"
        offset=0
        for _,_,signature in members:
            width,alignment,_,ref_kind=field_shape(signature,resolve)
            need(alignment in (1,2,4) and 0<width<=32,label)
            offset=(offset+alignment-1)&-alignment
            if ref_kind is not None:
                refs.append(offset)
            offset+=width
        need(tuple(refs)==LOCAL_LANGUAGE_REFS.get(name,()) and offset<=64,label)
        return (offset+3)&-4,4

    def game_tmp_tag_stack(self,coded,arity,sig,at,trail=()):
        """Only original TMP's closed array-reference + Int32 storage."""
        label="unverified_tmp_tag_stack_storage"
        if coded != TMP_TAG_STACK<<2 or self.assembly!=ASSEMBLY:
            return None
        row,_,tok=self.row(coded)
        flags=row.Flags
        parent=row.Extends
        need(self.digest==ASSET_LOADER_GAME_SHA and arity==1 and
             type_name(row)=="TMPro.TMP_XmlTagStack`1" and flags.tdSequentialLayout and
             not flags.tdExplicitLayout and not flags.tdAutoLayout and not flags.tdInterface and
             id(row) not in self.explicit and table_name(parent)=="TypeRef" and
             id(parent.row) in self.ref_ids,label)
        self.scoped(parent.row,"mscorlib","System.ValueType")
        params=[g for g in rows(self.tables,"GenericParam") if g.Owner.row is row]
        need(len(params)==1 and params[0].Number==0 and
             not any(g.Owner.row is params[0] for g in rows(self.tables,"GenericParamConstraint")),
             label)
        need(tuple((n,s) for _,n,s in self.row_fields(row))==
             (("itemStack",b"\x06\x1d\x13\x00"),("index",b"\x06\x08")),label)
        argument=sig[at:at+1]
        if argument in (b"\x08",b"\x0c"):
            end=at+1
        else:
            need(argument==b"\x11",label)
            try:
                arg,end=coded_index(sig,at+1)
            except ValueError:
                raise StageStorageError(label) from None
            value,external,_=self.row(arg)
            if external and type_name(value)=="UnityEngine.Color32":
                self.engine_color32(value)
            else:
                need(not external and self.type_ids[id(value)]==TMP_MATERIAL_REFERENCE and
                     type_name(value)=="TMPro.MaterialReference",label)
                self.game_sequential_value(value,trail)
        return (8,4,tok,"embedded_ref_value"),end

    def engine_color32(self,ref):
        """Authenticate the overlaid four bytes without broad explicit-layout support."""
        label="unverified_color32_storage"
        table,target=self.scoped(ref,"UnityEngine.CoreModule","UnityEngine.Color32")
        parent=target.Extends
        need(target.Flags.tdExplicitLayout and not target.Flags.tdSequentialLayout and
             not target.Flags.tdAutoLayout and not target.Flags.tdInterface and
             not any(g.Owner.row is target for g in rows(table,"GenericParam")) and
             table_name(parent)=="TypeRef" and any(r is parent.row for r in rows(table,"TypeRef")),label)
        self.scoped(parent.row,"mscorlib","System.ValueType")
        instance=[f.row for f in target.FieldList if not f.row.Flags.fdStatic]
        need(len(instance)==5 and len({id(f) for f in instance})==5,label)
        want={"rgba":(b"\x06\x08",0),"r":(b"\x06\x05",0),"g":(b"\x06\x05",1),
              "b":(b"\x06\x05",2),"a":(b"\x06\x05",3)}
        seen={}
        for f in instance:
            offsets=[x.Offset for x in rows(table,"FieldLayout") if x.Field.row is f]
            name=str(f.Name)
            need(name not in seen and any(r is f for r in rows(table,"Field")) and
                 not f.Flags.fdLiteral and not f.Flags.fdHasFieldRVA and len(offsets)==1,label)
            seen[name]=(blob(f.Signature),offsets[0])
        sizes=[r for r in rows(table,"ClassLayout") if r.Parent.row is target]
        need(seen==want and (not sizes or (len(sizes)==1 and sizes[0].PackingSize in (0,4,8) and
                                          sizes[0].ClassSize in (0,4))),label)
        return 4,4

    def game_sequential_value(self,row,trail=()):
        """Prove plain sequential game fields and embedded ref offsets only."""
        label="unverified_game_sequential_value"
        parent=row.Extends
        flags=row.Flags
        need(self.digest==ASSET_LOADER_GAME_SHA and id(row) in self.type_ids and
             id(row) not in trail and len(trail)<6 and flags.tdSequentialLayout and
             not flags.tdExplicitLayout and not flags.tdAutoLayout and not flags.tdInterface and
             id(row) not in self.generic and id(row) not in self.explicit and
             table_name(parent)=="TypeRef" and id(parent.row) in self.ref_ids,label)
        self.scoped(parent.row,"mscorlib","System.ValueType")
        offset,alignment=0,1
        references=[]
        members=list(self.row_fields(row))
        need(0<len(members)<=64,label)
        path=(*trail,id(row))
        for _,_,sig in members:
            embedded=[]
            def resolve(kind,coded):
                target,external,tok=self.row(coded)
                if kind==0x12:
                    tok,_=self.resolve_reference(coded)
                    return 4,4,tok,"class"
                if not external and parent_type_name(target)=="System.ValueType":
                    width,align,refs=self.game_sequential_value(target,path)
                    if sig[:2]==b"\x06\x11":
                        embedded.extend(refs)
                else:
                    width,align=self.value_shape(coded,path)
                return width,align,None,None
            width,align,_,ref_kind=field_shape(sig,resolve,resolve_closed_value=
                lambda coded,arity,sig,at:self.game_tmp_tag_stack(coded,arity,sig,at,path))
            need(0<width<=512 and align in (1,2,4) and
                 (not embedded or ref_kind is None),label)
            offset=(offset+align-1)&-align
            for local in ((0,) if ref_kind is not None else embedded):
                need(0<=local<=width-4 and not (offset+local)&3,label)
                references.append(offset+local)
            offset+=width
            alignment=max(alignment,align)
            need(offset<=512 and len(references)<=64,label)
        return (offset+alignment-1)&-alignment,alignment,tuple(references)

    def linked_ui_primitive_value(self,ref,name):
        """Prove small scalar-only values from the exact linked Unity SDK."""
        label="opaque_value_storage"
        scope=ref.ResolutionScope
        need(self.assembly==UNITY_UI+".dll" and self.digest==AUDITED_UI_SHA and
             name.startswith("UnityEngine.") and table_name(scope)=="AssemblyRef" and
             scope.row is not None,label)
        module=str(scope.row.Name)
        if module=="UnityEngine":
            module=str(self.engine_forwarder(ref,name).Name)
        need(module in ENGINE_OBJECT_IMAGE_SCOPES,label)
        table,target=self.scoped(ref,module,name)
        need(not target.Flags.tdInterface and not target.Flags.tdAbstract and
             not any(g.Owner.row is target for g in rows(table,"GenericParam")),label)
        parent=target.Extends
        need(table_name(parent)=="TypeRef" and parent.row is not None and
             any(r is parent.row for r in rows(table,"TypeRef")),label)
        base=type_name(parent.row)
        need(base in ("System.Enum","System.ValueType"),label)
        self.scoped(parent.row,"mscorlib",base)
        fields=tuple(e.row for e in target.FieldList if not e.row.Flags.fdStatic)
        need(1<=len(fields)<=16 and all(any(r is f for r in rows(table,"Field")) and
             not f.Flags.fdLiteral and not f.Flags.fdHasFieldRVA for f in fields) and
             not any(r.Field.row in fields for r in rows(table,"FieldLayout")),label)
        signatures=tuple(blob(f.Signature) for f in fields)
        if base=="System.Enum":
            need(len(fields)==1 and str(fields[0].Name)=="value__" and
                 fields[0].Flags.fdSpecialName and fields[0].Flags.fdRTSpecialName and
                 signatures[0] in {b"\x06"+bytes([x]) for x in (4,5,6,7,8,9)}
                 and not any(l.Parent.row is target for l in rows(table,"ClassLayout")),label)
            w=SCALARS[signatures[0][1]]
            return w,w
        need(target.Flags.tdSequentialLayout and not target.Flags.tdExplicitLayout and
             all(len(sig)==2 and sig[0]==6 and sig[1] in SCALARS for sig in signatures),label)
        try:
            size,align,refs,_=self.md.value_layout(table,target)
        except ValueError:
            raise StageStorageError(label) from None
        need(0<size<=64 and align in (1,2,4) and not refs,label)
        return size,align

    def linked_bounds(self,ref):
        """Validate the 2017 Bounds pair and the linked module's own Vector3."""
        label="unverified_engine_bounds_storage"
        table,bounds=self.scoped(ref,"UnityEngine.CoreModule","UnityEngine.Bounds")
        defs,fields=rows(table,"TypeDef"),rows(table,"Field")

        def members(decl,width):
            parent=decl.Extends
            flags=decl.Flags
            need(any(r is decl for r in defs) and flags.tdSequentialLayout and
                 not flags.tdAutoLayout and not flags.tdExplicitLayout and not flags.tdInterface and
                 not any(g.Owner.row is decl for g in rows(table,"GenericParam")) and
                 table_name(parent)=="TypeRef" and any(r is parent.row for r in rows(table,"TypeRef")),label)
            self.scoped(parent.row,"mscorlib","System.ValueType")
            layout=[r for r in rows(table,"ClassLayout") if r.Parent.row is decl]
            need(not layout or (len(layout)==1 and layout[0].PackingSize in (0,4,8) and
                                layout[0].ClassSize in (0,width)),label)
            result=[e.row for e in decl.FieldList if not e.row.Flags.fdStatic]
            order={id(r):i for i,r in enumerate(fields)}
            need(all(id(r) in order and not r.Flags.fdHasFieldRVA and not r.Flags.fdLiteral and
                     not any(q.Field.row is r for q in rows(table,"FieldLayout")) for r in result),label)
            indexes=[order[id(r)] for r in result]
            need(indexes==sorted(set(indexes)),label)
            return [(str(f.Name),blob(f.Signature)) for f in result]

        body=members(bounds,24)
        need([n for n,_ in body]==["m_Center","m_Extents"] and body[0][1]==body[1][1],label)
        sig=body[0][1]
        need(sig[:2]==b"\x06\x11",label)
        try:
            coded,end=coded_index(sig,2)
        except ValueError:
            raise StageStorageError(label) from None
        need(end==len(sig) and coded&3==0 and 0<coded>>2<=len(defs),label)
        vector=defs[(coded>>2)-1]
        need(type_name(vector)=="UnityEngine.Vector3" and
             members(vector,12)==[(n,b"\x06\x0c") for n in "xyz"],label)
        return 24,4

    def value_shape(self,coded,trail=()):
        row,kind,tok=self.row(coded)
        name=type_name(row)
        if kind:
            if name in ENGINE_I32_ENUMS:
                return self.engine_i32_enum(row,name)
            if self.assembly==ASSEMBLY and name=="UnityEngine.Bounds":
                return self.linked_bounds(row)
            if self.assembly==ASSEMBLY and name=="UnityEngine.Color32":
                return self.engine_color32(row)
            if name==UI_TRACKER:
                need(not trail,"unsupported_ui_value_reference")
                return self.driven_rect_tracker(row)
            names=ENGINE_VALUE_FIELDS.get(name)
            if names is None:
                return self.linked_ui_primitive_value(row,name)
            width=len(names)*4
            table,target=self.scoped(row,"UnityEngine.CoreModule",name)
            parent=target.Extends
            need(table_name(parent)=="TypeRef" and table_name(parent.row.ResolutionScope)=="AssemblyRef"
                 and identity(parent.row.ResolutionScope.row)[-1]==STRONG_MONO,
                 "opaque_value_storage")
            self.scoped(parent.row,"mscorlib","System.ValueType")
            got=self.md.value_layout(table,target)
            need(got[:3]==(width,4,()) and got[3]==tuple((i,4) for i in range(0,width,4))
                 and tuple((str(f.row.Name),blob(f.row.Signature)) for f in target.FieldList if not f.row.Flags.fdStatic)
                     ==tuple((n,b"\x06\x0c") for n in names),
                 "opaque_value_storage")
            return width,4
        if self.assembly==ASSEMBLY and parent_type_name(row)=="System.ValueType":
            if self.type_ids.get(id(row)) in LOCAL_LANGUAGE_VALUES:
                return self.game_language_value(row,trail)
            width,alignment,_=self.game_sequential_value(row,trail)
            return width,alignment
        if self.assembly==UNITY_UI+".dll" and parent_type_name(row)=="System.ValueType":
            if name in UI_EMBEDDED_REFS:
                need(not trail,"unsupported_ui_value_reference")
                return self.ui_embedded_value(row)
            return self.ui_plain_value(row,trail)
        parent=row.Extends
        need(table_name(parent)=="TypeRef" and type_name(parent.row)=="System.Enum" and id(row) not in self.generic,
             "opaque_value_storage")
        self.scoped(parent.row,"mscorlib","System.Enum")
        f=[e.row for e in row.FieldList if not e.row.Flags.fdStatic]
        need(len(f)==1 and str(f[0].Name)=="value__" and blob(f[0].Signature)==b"\x06\x08"
             and f[0].Flags.fdRTSpecialName and f[0].Flags.fdSpecialName and not f[0].Flags.fdHasFieldRVA
             and not f[0].Flags.fdLiteral,"opaque_value_storage")
        return 4,4

    def ui_embedded_value(self,row):
        """Validate the typed reference words in two original 2017 UI structs."""
        label="unverified_ui_embedded_value"
        name=type_name(row)
        parent=row.Extends
        need(name in UI_EMBEDDED_REFS and table_name(parent)=="TypeRef"
             and parent.row is not None and id(parent.row) in self.ref_ids
             and row.Flags.tdSequentialLayout and not row.Flags.tdExplicitLayout
             and not row.Flags.tdAutoLayout and not row.Flags.tdInterface
             and id(row) not in self.generic and id(row) not in self.explicit,label)
        self.scoped(parent.row,"mscorlib","System.ValueType")
        specs=(("m_Mode","Mode"),("m_SelectOnUp","UnityEngine.UI.Selectable"),
               ("m_SelectOnDown","UnityEngine.UI.Selectable"),("m_SelectOnLeft","UnityEngine.UI.Selectable"),
               ("m_SelectOnRight","UnityEngine.UI.Selectable")) if name==UI_NAVIGATION else tuple(
                   ("m_"+state+"Sprite","UnityEngine.Sprite") for state in ("Highlighted","Pressed","Disabled"))
        slots=list(self.row_fields(row))
        need(tuple(n for _,n,_ in slots)==tuple(n for n,_ in specs),label)
        for i,((_,_,sig),(_,expected)) in enumerate(zip(slots,specs)):
            is_enum=name==UI_NAVIGATION and i==0
            need(sig[:2]==(b"\x06\x11" if is_enum else b"\x06\x12"),label)
            try:
                coded,end=coded_index(sig,2)
            except ValueError:
                raise StageStorageError(label) from None
            target,external,_=self.row(coded)
            need(end==len(sig) and type_name(target)==expected,label)
            if is_enum:
                owners=[r.EnclosingClass.row for r in rows(self.tables,"NestedClass") if r.NestedClass.row is target]
                need(not external and len(owners)==1 and owners[0] is row and self.value_shape(coded)==(4,4),label)
            else:
                need(bool(external)==(name==UI_SPRITE_STATE),label)
                self.resolve_reference(coded)
        return len(slots)*4,4

    def ui_plain_value(self,row,trail):
        """Non-reference, naturally packed, exact sequential UI value only."""
        parent=row.Extends
        need(id(row) not in trail and len(trail)<8 and
             row.Flags.tdSequentialLayout and not row.Flags.tdExplicitLayout and
             not row.Flags.tdAutoLayout and not row.Flags.tdInterface and
             id(row) not in self.generic and id(row) not in self.explicit,
             "unsupported_ui_value_layout")
        self.scoped(parent.row,"mscorlib","System.ValueType")

        def nested(kind,coded):
            need(kind==0x11,"unsupported_ui_value_reference")
            width,alignment=self.value_shape(coded,(*trail,id(row)))
            return width,alignment,None,None

        cursor,highest,field_count=0,1,0
        for _,_,signature in self.row_fields(row):
            width,alignment,_,ref_storage=field_shape(signature,nested)
            need(ref_storage is None and alignment in (1,2,4) and 0<width<=256,
                 "unsupported_ui_value_reference")
            cursor=((cursor+alignment-1)&-alignment)+width
            highest=max(highest,alignment)
            field_count+=1
            need(field_count<=64 and cursor<=256,"unsupported_ui_value_capacity")
        need(field_count>0,"unsupported_ui_value_layout")
        return (cursor+highest-1)&-highest,highest

    def row_fields(self,row):
        previous=0
        for entry in row.FieldList:
            f=entry.row
            rid=self.field_ids.get(id(f),0)
            need(rid>previous,"noncanonical_field_order")
            previous=rid
            if f.Flags.fdStatic:
                continue
            need(not f.Flags.fdLiteral and not f.Flags.fdHasFieldRVA and id(f) not in self.explicit_fields,
                 "noncanonical_instance_field")
            name=str(f.Name)
            need(bool(name),"noncanonical_instance_field")
            yield token(0x04000000|rid),name,blob(f.Signature)

    def build(self,scope,canonical,*,_prefix=False):
        asm,namespace,name=scope
        need(asm==self.assembly and (not _prefix or asm==UNITY_UI+".dll"),"foreign_script_image")
        matches=[t for t in self.types if str(t.TypeName)==name and str(t.TypeNamespace or "")==namespace
                 and id(t) not in self.nested]
        need(len(matches)==1,"unverified_script_typedef")
        target=matches[0]
        need((_prefix or not target.Flags.tdAbstract) and not target.Flags.tdInterface,
             "unverified_concrete_script")
        cursor=target
        foreign_prefix=None
        rewired_prefix=None
        asset_prefix=None
        chain=[]
        visited=set()
        while True:
            rid=self.type_ids.get(id(cursor),0)
            need(rid and rid not in visited and len(chain)<24,"unverified_component_inheritance")
            visited.add(rid)
            need(cursor.Flags.tdAutoLayout and not cursor.Flags.tdExplicitLayout and not cursor.Flags.tdSequentialLayout
                 and not cursor.Flags.tdInterface and id(cursor) not in self.generic
                 and id(cursor) not in self.explicit,"unverified_component_layout")
            chain.append((token(0x02000000|rid),type_name(cursor),cursor))
            parent=cursor.Extends
            parent_kind=table_name(parent)
            if parent_kind=="TypeSpec" and self.assembly==ASSEMBLY and rid in ASSET_LOADER_LEAVES:
                try:
                    asset_prefix=self.asset_loader_prefix(cursor)
                except StageStorageError as exc:
                    exc.private.setdefault("type_name","AssetLoader`1")
                    raise
                break
            if parent_kind=="TypeRef":
                # Direct Unity MonoBehaviours and same-image derived wrappers
                # share the measured zero-byte managed engine prefix. Native
                # engine state is separate; all other roots remain unproven.
                need(id(parent.row) in self.ref_ids,"unverified_component_inheritance")
                parent_name=type_name(parent.row)
                if parent_name=="UnityEngine.MonoBehaviour":
                    self.scoped(parent.row,"UnityEngine.CoreModule",parent_name)
                elif self.assembly==ASSEMBLY and parent_name in (REWIRED_EMPTY_STORE,REWIRED_INPUT_BASE):
                    try:
                        rewired_prefix=(self.empty_rewired_store if parent_name==REWIRED_EMPTY_STORE
                                        else self.rewired_input_prefix)(parent.row)
                    except StageStorageError as exc:
                        exc.private.setdefault("base_module",REWIRED)
                        raise
                elif self.assembly==ASSEMBLY and parent_name==UI_BEHAVIOUR:
                    self.empty_ui_prefix(parent.row)
                elif self.assembly==ASSEMBLY and parent_name.startswith(
                        ("UnityEngine.UI.","UnityEngine.EventSystems.")):
                    try:
                        foreign_prefix=self.linked_ui_prefix(parent.row,canonical)
                    except StageStorageError as exc:
                        exc.private.setdefault("base_module",UNITY_UI)
                        exc.private.setdefault("base_type",parent_name)
                        raise
                else:
                    scope=getattr(parent.row,"ResolutionScope",None)
                    detail=StageStorageError("unverified_component_inheritance")
                    if table_name(scope)=="AssemblyRef" and scope.row is not None:
                        detail.private["base_module"]=str(scope.row.Name)
                    raise detail
                break
            need((self.assembly!=ASSEMBLY or chain[-1][:2]!=(BASE,"AbstractMonoBehaviour")) and
                 parent_kind=="TypeDef" and parent.row is not None,"unverified_component_inheritance")
            cursor=parent.row

        layout={"fields":{},"object_sizes":{},"inherited_prefixes":{},"reference_slot_shapes":{},
                "ref_types":{},"external_types":{},"verified_i32_enum_fields":[],"verified_rgba_fields":[]}
        offset=0
        if foreign_prefix is not None:
            layout["linked_ui_prefix"]=foreign_prefix
            offset=foreign_prefix["authoritative_component"]["instance_payload_bytes"]
        if rewired_prefix is not None:
            layout["linked_rewired_prefix"]=rewired_prefix
            offset=rewired_prefix["instance_payload_bytes"]
        if asset_prefix is not None:
            layout["closed_asset_loader_prefix"]=asset_prefix
            offset=asset_prefix["instance_payload_bytes"]
        previous=None
        source_embedded_refs={}

        def resolve(kind,coded):
            if kind==0x11:
                row,external,tok=self.row(coded)
                name=type_name(row)
                try:
                    if (not external and self.assembly==ASSEMBLY and
                        self.type_ids.get(id(row)) not in LOCAL_LANGUAGE_VALUES and
                        parent_type_name(row)=="System.ValueType"):
                        width,alignment,embedded=self.game_sequential_value(row)
                        if embedded:
                            source_embedded_refs[tok]=embedded
                            layout["ref_types"][tok]=name
                            return width,alignment,tok,"embedded_ref_value"
                    else:
                        width,alignment=self.value_shape(coded)
                except StageStorageError as exc:
                    exc.private.setdefault("type_name",name)
                    exc.private.setdefault("type_token",tok)
                    if str(exc)=="opaque_value_storage":
                        if external:
                            scope=getattr(row,"ResolutionScope",None)
                            exc.private.setdefault("opaque_origin","linked" if table_name(scope)=="AssemblyRef" else "nested")
                            if table_name(scope)=="AssemblyRef" and scope.row is not None:
                                exc.private.setdefault("opaque_module",str(scope.row.Name))
                        else:
                            parent=getattr(row,"Extends",None)
                            parent_name=(type_name(parent.row) if table_name(parent) in ("TypeRef","TypeDef")
                                         and parent.row is not None else None)
                            exc.private.setdefault("opaque_origin",
                                {"System.Enum":"local_enum","System.ValueType":"local_struct"}.get(parent_name,"local_other"))
                    raise
                if external and name==UI_TRACKER and width==4:
                    layout["ref_types"][tok]=name
                    layout["external_types"][tok]=name
                    return width,alignment,tok,"embedded_ref_value"
                if not external and self.assembly==ASSEMBLY and name in LOCAL_LANGUAGE_REFS:
                    layout["ref_types"][tok]=name
                    return width,alignment,tok,"embedded_ref_value"
                if not external and self.assembly==UNITY_UI+".dll" and name in UI_EMBEDDED_REFS:
                    layout["ref_types"][tok]=name
                    return width,alignment,tok,"embedded_ref_value"
                return width,alignment,None,None
            tok,label=self.resolve_reference(coded)
            layout["ref_types"][tok]=label
            if coded&3:
                layout["external_types"][tok]=label
            return 4,4,tok,"class"

        def resolve_container(coded,arity):
            try:
                tok,label=self.resolve_closed_container(coded,arity)
            except StageStorageError as exc:
                tag,rid=coded&3,coded>>2
                known=self.types if tag==0 else self.refs if tag==1 else ()
                if 0<rid<=len(known):
                    row,_,tok=self.row(coded)
                    exc.private.setdefault("type_name",type_name(row))
                    exc.private.setdefault("type_token",tok)
                    scope=getattr(row,"ResolutionScope",None)
                    if tag==1 and table_name(scope)=="AssemblyRef" and scope.row is not None:
                        exc.private.setdefault("assembly",str(scope.row.Name))
                    exc.private.setdefault("generic_origin","linked" if tag==1 else "local")
                    exc.private.setdefault("generic_arity",arity)
                raise
            layout["ref_types"][tok]=label
            if coded&3:
                layout["external_types"][tok]=label
            return 4,4,tok,"closed_generic_class"

        def resolve_tween(coded,arity,sig,at):
            try:
                proof=self.linked_tween_storage(coded,arity,sig,at)
            except StageStorageError as exc:
                if str(exc)=="unverified_ui_tween_storage":
                    exc.private.setdefault("type_name",TWEEN_RUNNER)
                raise
            if proof is None:
                return None
            tok,label,end=proof
            layout["ref_types"][tok]=label
            return (4,4,tok,"closed_generic_class"),end

        def resolve_closed_value(coded,arity,sig,at):
            proof=self.game_tmp_tag_stack(coded,arity,sig,at)
            if proof is not None:
                (_,_,tok,_),_=proof
                layout["ref_types"][tok]="TMPro.TMP_XmlTagStack`1"
                source_embedded_refs[tok]=(0,)
            return proof

        def resolve_array(sig,at):
            proof=self.linked_ui_vertex_array(sig,at)
            if proof is None:
                return None
            tok,end=proof
            layout["ref_types"][tok]=UI_VERTEX
            layout["external_types"][tok]=UI_VERTEX
            return (4,4,tok,"szarray"),end

        for owner,fullname,decl in reversed(chain):
            need(owner not in layout["object_sizes"],"unverified_component_inheritance")
            if previous is not None:
                layout["inherited_prefixes"][owner]=previous
            layout["ref_types"][owner]=fullname
            own=[]
            for member,field_name,sig in self.row_fields(decl):
                need(member not in layout["fields"] and member not in [r[0] for r in own],
                     "noncanonical_field_order")
                try:
                    if asset_prefix is not None and self.type_ids.get(id(decl))==0x3b2:
                        raw_ref,ref_name=self.sprite_atlas_request_storage(decl,member,sig)
                        layout["ref_types"][raw_ref]=ref_name
                        layout["external_types"][raw_ref]=ref_name
                        width,alignment,ref_kind=4,4,"closed_generic_class"
                    else:
                        width,alignment,raw_ref,ref_kind=field_shape(sig,resolve,resolve_container,resolve_tween,resolve_array,resolve_closed_value)
                    if self.assembly==UNITY_UI+".dll" and sig[:2]==b"\x06\x11" and (width,alignment)==(16,4):
                        target,external,_=self.row(coded_index(sig,2)[0])
                        if external and type_name(target)=="UnityEngine.Color" and ref_kind is None:
                            layout["verified_rgba_fields"].append(member)
                    if self.assembly==UNITY_UI+".dll" and sig[:2]==b"\x06\x11" and (width,alignment)==(4,4):
                        target,external,_=self.row(coded_index(sig,2)[0])
                        if ((external and type_name(target) in ENGINE_I32_ENUMS) or
                            (not external and parent_type_name(target)=="System.Enum")):
                            layout["verified_i32_enum_fields"].append(member)
                except StageStorageError as exc:
                    exc.private.update(owner_type=owner,field_token=member,field_name=field_name)
                    raise
                offset=(offset+alignment-1)&-alignment
                own.append((member,field_name,sig,offset,width,raw_ref,ref_kind))
                offset+=width
                need(offset<=65532,"managed_storage_capacity")
            offset=(offset+3)&-4
            layout["object_sizes"][owner]=offset
            for member,field_name,sig,off,width,raw_ref,ref_kind in own:
                layout["fields"][member]={"owner":fullname,"owner_token":owner,"symbol":fullname+"::"+field_name,
                                          "signature_hex":sig.hex(),"offset":off,"object_size":offset}
                if ref_kind is not None:
                    layout["reference_slot_shapes"][member]={"shape":ref_kind,"raw_type_token":raw_ref,"width":width}
                    if ref_kind=="embedded_ref_value":
                        value_name=layout["ref_types"][raw_ref]
                        offsets=(0,) if value_name==UI_TRACKER else (
                            source_embedded_refs.get(raw_ref) or UI_EMBEDDED_REFS.get(value_name) or
                            LOCAL_LANGUAGE_REFS.get(value_name))
                        need(offsets is not None and all(0<=i<=width-4 for i in offsets),"unverified_ui_embedded_value")
                        layout["reference_slot_shapes"][member]["embedded_offsets"]=list(offsets)
            previous=owner
        compare_canonical(layout,canonical,same_image=self.assembly==ASSEMBLY)
        own_token=chain[0][0]
        size=layout["object_sizes"][own_token]
        need(0<size<=65532 and not size&3,"managed_storage_capacity")
        layout.update(assembly=self.assembly,assembly_sha256=self.digest,engine_root_payload_prefix=0,
                      covers_runtime_instantiation=False,external_prefix_only=_prefix,authoritative_component={
            "abi":"cuphead-arm32-source-component-v1","assembly":self.assembly,"assembly_sha256":self.digest,
            "inherits_verified_engine_monobehaviour":True,"namespace":namespace,"class":name,
            "typedef_token":int(own_token,16),"instance_payload_bytes":size})
        return layout


def field_shape(sig,resolve,resolve_container=None,resolve_special=None,resolve_array=None,resolve_closed_value=None):
    need(type(sig) is bytes and 2<=len(sig)<=32 and sig[0]==6,"unsupported_field_storage")
    def element(pos,depth):
        need(pos<len(sig) and depth<=4,"unsupported_field_storage")
        k=sig[pos]
        if k in SCALARS:
            w=SCALARS[k]
            return (w,w,None,None),pos+1
        if k in (0x0e,0x1c):
            return (4,4,None,"string" if k==0x0e else "object"),pos+1
        if k in (0x11,0x12):
            try:
                coded,next_=coded_index(sig,pos+1)
            except ValueError:
                raise StageStorageError("unsupported_field_storage") from None
            return resolve(k,coded),next_
        if k==0x1d:
            if resolve_array is not None:
                special=resolve_array(sig,pos+1)
                if special is not None:
                    return special
            _,next_=element(pos+1,depth+1)
            return (4,4,None,"szarray"),next_
        if k==0x15:
            # GENERICINST (CLASS | VALUETYPE) TypeDefOrRef GenArgCount Type*.
            # Only authenticated closed shapes may contribute storage.
            # This does not implement generic collection behavior.
            label="unsupported_generic_storage"
            need(pos+1<len(sig) and sig[pos+1] in (0x11,0x12),label)
            try:
                coded,at=coded_index(sig,pos+2)
                arity,at=coded_index(sig,at)
            except ValueError:
                raise StageStorageError(label) from None
            need(1<=arity<=4,label)
            if sig[pos+1]==0x11:
                special=None if resolve_closed_value is None else resolve_closed_value(coded,arity,sig,at)
                if special is None:
                    error=StageStorageError(label)
                    error.private.update(generic_value=True,generic_arity=arity)
                    raise error
                return special
            need(resolve_container is not None,label)
            if resolve_special is not None:
                special=resolve_special(coded,arity,sig,at)
                if special is not None:
                    return special
            container=resolve_container(coded,arity)
            for _ in range(arity):
                _,at=element(at,depth+1)
            return container,at
        raise StageStorageError("unsupported_field_storage")
    shape,end=element(1,0)
    need(end==len(sig),"unsupported_field_storage")
    return shape


def compare_canonical(new,known,*,same_image=True):
    """Every shared prefix must preserve both field shape and native offset."""
    shared=set(new["object_sizes"])
    # Require a project-canonical proof of the engine root contract even
    # for a disjoint inheritance chain, but compare only shared TypeDefs.
    need(any(BASE in p["object_sizes"] and p.get("engine_root_payload_prefix")==0
             for p in known),"canonical_parent_missing")
    if not same_image:
        return  # CLR RIDs are local to each metadata image.
    for old in known:
        common=shared & old["object_sizes"].keys()
        for owner in common:
            need(new["object_sizes"][owner]==old["object_sizes"][owner] and
                 new["inherited_prefixes"].get(owner)==old["inherited_prefixes"].get(owner) and
                 {k:x for k,x in old["fields"].items() if x["owner_token"]==owner}==
                 {k:x for k,x in new["fields"].items() if x["owner_token"]==owner},
                 "canonical_parent_conflict")
        for key in new["fields"].keys() & old["fields"].keys():
            need(new["fields"][key]==old["fields"][key] and
                 new["reference_slot_shapes"].get(key)==old["reference_slot_shapes"].get(key),
                 "canonical_parent_conflict")


@dataclass(frozen=True)
class StageStorageEvidence:
    layouts: tuple=field(repr=False)
    refusals: tuple=field(repr=False)
    private_refusal_details: tuple=field(repr=False,default=())

    @property
    def capabilities(self):
        return tuple(layout["authoritative_component"] for layout in self.layouts)

    def safe_counts(self):
        return {"new_storage_types":len(self.layouts),"unverified_storage_types":len(self.refusals),
                "storage_refusal_counts":dict(sorted(Counter(label for _,label in self.refusals).items())),
                "covers_managed_constructor_execution":False}


def prove_observed_stage_storage(graph,scripts,dll,proof):
    """Prove only concrete MonoScript scopes actually observed in exact level12."""
    try:
        from .cuphead_stage_abi_coverage import exact_script_key
        from .cuphead_stage_world_plan import build_plan
    except ImportError:
        from cuphead_stage_abi_coverage import exact_script_key
        from cuphead_stage_world_plan import build_plan
    plan=build_plan(graph)
    nodes={n["path_id"]:n for n in graph["objects"]}
    known=tuple(layout for _,_,layout in proof.scoped_layouts)
    enrolled={(ASSEMBLY,layout.get("authoritative_component",{}).get("namespace",""),name)
              for _,name,layout in proof.scoped_layouts}
    want=set()
    for root in plan["roots"]:
        for owner in root["owners"]:
            for component in owner["components"]:
                if component["type"]!="MonoBehaviour":
                    continue
                n=nodes[component["path_id"]]
                if n["status"] not in ("decoded","script_generated"):
                    continue
                exact=exact_script_key(n,nodes,plan["serialized_file"],scripts)
                if exact is not None and exact not in enrolled:
                    want.add(exact)
    need(len(want)<=64,"managed_storage_capacity")
    if not want:
        return StageStorageEvidence((),())
    meta=Metadata(dll)
    try:
        raw=RawStorage(meta,proof.assembly_sha256)
        accepted=[]; rejected=[]; details=[]
        for item in sorted(want):
            try:
                accepted.append(raw.build(item,(*known,*accepted)))
            except StageStorageError as exc:
                rejected.append((item,str(exc)))
                if exc.private:
                    details.append((item,dict(exc.private)))
            except ValueError:
                rejected.append((item,"unverified_linked_layout"))
        return StageStorageEvidence(tuple(accepted),tuple(rejected),tuple(details))
    finally:
        meta.close()
